import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.tools import BaseTool

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.security.authorization import Authorizer
from hr_assistant.agents.workflow_security import (
    employee_target_denial,
    validate_evidence_before_llm,
)


class FakeChatOpenAI:
    calls = 0

    def __init__(self, **_kwargs):
        pass

    def invoke(self, _messages):
        type(self).calls += 1
        return SimpleNamespace(content="Synthetic test answer.")


def _demo_user(username="kavya.gill"):
    db = connect()
    try:
        return HRRepository(db).identity(username)
    finally:
        db.close()


def test_employee_profile_uses_exact_database_column_allowlist():
    db = connect()
    try:
        identity = HRRepository(db).identity("kavya.gill")
        _, allowed = Authorizer(db).require(identity, "employees", identity.employee_id)
        expected = {part.strip() for part in allowed.split("(", 1)[0].split(";", 1)[0].split(",")}
        statements = []
        db.set_trace_callback(statements.append)

        result = HRRepository(db).own_profile(identity)

        select = next(s for s in statements if s.lstrip().upper().startswith("SELECT") and "FROM v_employee_directory" in s)
        projection = select.split("FROM", 1)[0].split("SELECT", 1)[1]
        selected = {part.strip().lower() for part in projection.split(",")}
        assert selected == {column.lower() for column in expected}
        assert set(result) == {column.lower() for column in expected}
        assert not {"department_id", "grade_id", "employment_status", "date_of_joining"} & selected
    finally:
        db.close()


def test_employee_cross_employee_private_prompt_is_denied_before_tools_db_or_llm(monkeypatch):
    from langchain_openai import ChatOpenAI
    import hr_assistant.tools as tool_module
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    db = connect()
    try:
        other_id = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    called = {"db": 0, "tools": 0}
    from hr_assistant.database import connection

    def forbidden_connect(*_args, **_kwargs):
        called["db"] += 1
        raise AssertionError("Denied prompt must not open a database connection")

    def forbidden_tools(_identity):
        called["tools"] += 1
        raise AssertionError("Denied prompt must not construct or execute tools")

    monkeypatch.setattr(connection, "connect", forbidden_connect)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({
        "question": f"Show the private profile for employee {other_id}.",
        "identity": identity,
    })

    denied = "not authorised" in state.get("answer", "").lower()
    record_count = len(state.get("records", []))
    source_count = len(state.get("sources", []))
    assert denied
    assert record_count == 0
    assert source_count == 0
    assert called == {"db": 0, "tools": 0}
    assert FakeChatOpenAI.calls == 0


def test_employee_named_private_target_detection_is_fail_closed():
    identity = _demo_user()
    assert employee_target_denial("What is Alice Smith's salary?", identity)
    assert employee_target_denial("What is the salary for alice smith?", identity)
    assert employee_target_denial("What is their salary?", identity)
    assert employee_target_denial("Show me employee salaries.", identity)
    assert employee_target_denial("Show the profile for another employee.", identity)
    assert employee_target_denial("What is my manager's payslip?", identity)
    assert employee_target_denial("Show me the team's payroll totals.", identity)
    assert employee_target_denial("What is my current leave balance?", identity) is None
    assert employee_target_denial("What is my leave balance for the year?", identity) is None
    assert employee_target_denial("What is my salary?", identity) is None
    assert employee_target_denial("Show payroll data.", identity)
    assert employee_target_denial("Get the employee profile.", identity)


def test_employee_leave_balance_policy_uses_handbook_only(monkeypatch):
    import hr_assistant.tools as tool_module
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    called = []
    monkeypatch.setattr(tool_module, "search", lambda query, _identity: called.append(query) or [])
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({
        "question": "What is the leave balance policy?",
        "identity": identity,
    })

    assert called
    assert FakeChatOpenAI.calls == 0
    assert not state.get("records")


def test_restricted_handbook_evidence_is_rejected_before_chat_model(monkeypatch):
    import hr_assistant.tools as tool_module
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    metadata = {
        "document_id": "DFS-HR-HB-2027-V7",
        "document_title": "Deccan Financial Services Employee Handbook",
        "document_version": "7.0",
        "effective_date": "2027-01-01",
        "chapter_number": "27",
        "chapter_title": "Manager's Guide",
        "section_title": "Synthetic restricted test section",
        "policy_id": "DFS-MGR-27.3",
        "page_number": 71,
        "pdf_page_index": 70,
        "printed_page_number": 71,
        "access_tier": "MGR",
        "source_file": "handbook.pdf",
    }
    sentinel = "RESTRICTED_TEST_SENTINEL"
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "search", lambda _query, _identity: [{"text": sentinel, "metadata": metadata}])
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": "What is the annual leave policy?", "identity": identity})

    assert FakeChatOpenAI.calls == 0
    answer = state.get("answer", "")
    source_count = len(state.get("sources", []))
    assert sentinel not in answer
    assert source_count == 0
    assert "could not verify" in answer.lower()


def test_database_evidence_for_another_employee_is_rejected():
    identity = _demo_user()
    db = connect()
    try:
        other_id = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    with pytest.raises(PermissionError):
        validate_evidence_before_llm(
            identity,
            evidence=[],
            records=[{"employee_id": other_id, "email": "synthetic.invalid@example.invalid"}],
            sources=[{
                "kind": "database",
                "source": "Deccan HR sample database (snapshot 2026-12-07)",
                "tables": ["employees"],
                "record_period": [],
                "scope": "authenticated employee",
            }],
        )


def test_foreign_database_record_is_discarded_before_model_context(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    db = connect()
    try:
        other_id = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()
    marker = "FOREIGN_RECORD_TEST_SENTINEL"
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(
        HRRepository,
        "own_profile",
        lambda _self, _identity: {"employee_id": other_id, "email": marker},
    )
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": "Show my profile.", "identity": identity})

    assert FakeChatOpenAI.calls == 0
    record_count = len(state.get("records", []))
    evidence_count = len(state.get("evidence", []))
    source_count = len(state.get("sources", []))
    answer = state.get("answer", "")
    assert record_count == 0
    assert evidence_count == 0
    assert source_count == 0
    assert marker not in answer
    assert "could not verify" in answer.lower()


def test_existing_langchain_tool_is_invoked_from_graph(monkeypatch):
    from langchain_openai import ChatOpenAI
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    invocations = []
    original_invoke = BaseTool.invoke

    def recording_invoke(tool, *args, **kwargs):
        invocations.append(tool.name)
        return original_invoke(tool, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", recording_invoke)
    FakeChatOpenAI.calls = 0

    graph = build_graph(identity)
    state = graph.invoke({"question": "What is my current leave balance?", "identity": identity})

    assert "leave_balance" in invocations
    assert len(graph.get_graph().nodes) == 7  # five workflow nodes plus START/END
    assert state.get("sources") and state["sources"][-1]["tables"] == ["leave_balances"]
    assert FakeChatOpenAI.calls == 1


def test_toolset_has_only_expected_parameterized_operations():
    from hr_assistant.tools import make_tools

    identity = _demo_user()
    tools = make_tools(identity)
    expected = {
        "handbook_search", "policy_id_lookup", "own_profile", "employee_profile", "leave_balance",
        "latest_payslip", "leave_application_history", "manager_pending_leave",
        "manager_training_status", "manager_direct_report_directory", "expense_claim_status", "employee_directory",
        "hr_admin_training_records", "hr_admin_performance_ratings",
    }
    assert {tool.name for tool in tools} == expected
    assert all(isinstance(tool, BaseTool) for tool in tools)
    assert all(not any(token in field.lower() for token in ("sql", "statement"))
               for tool in tools for field in tool.args)


@pytest.mark.parametrize(
    ("role", "question"),
    [
        ("EMPLOYEE", "What is my performance rating?"),
        ("EMPLOYEE", "Show my training records."),
        ("MANAGER", "Show performance ratings for my direct reports."),
        ("HR_ADMIN", "Show department headcount."),
    ],
)
def test_unsupported_data_categories_fail_without_tool_retrieval_or_model(role, question, monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database.repository import HRRepository

    db = connect()
    try:
        username = db.execute(
            "SELECT username FROM users_roles WHERE role=? AND is_active=1 ORDER BY username LIMIT 1",
            (role,),
        ).fetchone()[0]
        identity = HRRepository(db).identity(username)
    finally:
        db.close()
    calls = {"tools": 0, "db": 0}

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("Unsupported operation constructed tools")

    from hr_assistant.database import connection

    def forbidden_connect(*_args, **_kwargs):
        calls["db"] += 1
        raise AssertionError("Unsupported operation opened a repository connection")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr("hr_assistant.tools.make_tools", forbidden_tools)
    monkeypatch.setattr(connection, "connect", forbidden_connect)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    answer = state.get("answer", "").lower()
    assert any(message in answer for message in ("not supported", "not available", "not permitted"))
    assert calls == {"tools": 0, "db": 0}
    assert FakeChatOpenAI.calls == 0


def test_employee_policy_tool_denies_manager_tier_before_vector_access(monkeypatch):
    from hr_assistant.tools import make_tools
    import hr_assistant.rag.retriever as retriever

    identity = _demo_user()
    monkeypatch.setattr(
        retriever,
        "build_vector_store",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("Restricted policy reached vector retrieval")),
    )
    tool = {item.name: item for item in make_tools(identity)}["policy_id_lookup"]

    assert tool.invoke({"policy_id": "DFS-MGR-27.3"}) == []


def test_policy_researcher_invokes_handbook_langchain_tool(monkeypatch):
    from langchain_openai import ChatOpenAI
    import hr_assistant.tools as tool_module
    from hr_assistant.agents.graph import build_graph

    identity = _demo_user()
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "search", lambda _query, _identity: [])
    invocations = []
    original_invoke = BaseTool.invoke

    def recording_invoke(tool, *args, **kwargs):
        invocations.append(tool.name)
        return original_invoke(tool, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", recording_invoke)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": "What is the annual leave policy?", "identity": identity})

    assert "handbook_search" in invocations
    assert FakeChatOpenAI.calls == 0
    assert "could not verify" in state["answer"].lower()


def test_unauthorized_employee_expense_claim_is_filtered_in_sql(tmp_path):
    source = Path("data/database/deccan_hr.sqlite")
    copied = tmp_path / "security.sqlite"
    shutil.copy(source, copied)
    db = sqlite3.connect(copied)
    db.row_factory = sqlite3.Row
    try:
        repo = HRRepository(db)
        identity = repo.identity("kavya.gill")
        row = db.execute(
            "SELECT claim_id,employee_id FROM expense_claims WHERE employee_id<>? LIMIT 1",
            (identity.employee_id,),
        ).fetchone()
        assert row is not None
        target_id, claim_id = row["employee_id"], row["claim_id"]
        statements = []
        db.set_trace_callback(statements.append)

        assert repo.expense_status(identity, claim_id) is None

        query = next(statement for statement in statements if "FROM expense_claims" in statement)
        assert "AND employee_id=" in query
        assert target_id not in query
    finally:
        db.close()


def test_employee_tool_calls_cannot_retrieve_other_employee_records(monkeypatch):
    import hr_assistant.tools as tool_module

    db = connect()
    try:
        identity = HRRepository(db).identity("kavya.gill")
        other_id = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
        claim = db.execute(
            "SELECT claim_id FROM expense_claims WHERE employee_id<>? LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
        statements = []
        db.set_trace_callback(statements.append)
        monkeypatch.setattr(tool_module, "connect", lambda: db)
        monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
        tools = {item.name: item for item in tool_module.make_tools(identity)}

        for tool_name in ("leave_balance", "latest_payslip", "leave_application_history"):
            with pytest.raises(PermissionError):
                tools[tool_name].invoke({"employee_id": other_id})
        assert tools["expense_claim_status"].invoke({"claim_id": claim}) is None

        protected_tables = ("leave_balances", "payroll", "leave_applications", "expense_claims")
        business_queries = [
            statement for statement in statements
            if "FROM access_rules" not in statement
            and any(f"FROM {table}" in statement for table in protected_tables)
        ]
        assert len(business_queries) == 1
        assert "AND employee_id=" in business_queries[0]
        assert other_id not in business_queries[0]
    finally:
        db.close()
