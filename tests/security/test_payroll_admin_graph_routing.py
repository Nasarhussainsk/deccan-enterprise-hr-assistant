from types import SimpleNamespace

import pytest

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository


PROFILE_FIELDS = {
    "employee_id", "full_name", "email", "department_name", "designation", "location_name", "manager_name"
}
PAYSLIP_FIELDS = {
    "pay_period", "paid_days", "lop_days", "gross_earnings", "total_deductions", "net_pay",
    "payment_status", "payment_date",
}


class FakeChatOpenAI:
    calls = 0
    context = ""

    def __init__(self, **_kwargs):
        pass

    def invoke(self, messages):
        type(self).calls += 1
        type(self).context = messages[-1].content
        return SimpleNamespace(content="Authorized personal records are available.")


def _identity(role):
    db = connect()
    try:
        row = db.execute(
            "SELECT username FROM users_roles WHERE role=? AND is_active=1 ORDER BY username LIMIT 1",
            (role,),
        ).fetchone()
        assert row is not None
        return HRRepository(db).identity(row[0])
    finally:
        db.close()


@pytest.mark.parametrize("question", [
    "Show my own employee profile using my authenticated Payroll Admin identity.",
    "Show my own employee profile using my authenticated identity.",
])
def test_payroll_admin_explicit_own_profile_routes_to_profile_source(question, monkeypatch):
    from hr_assistant.agents.graph import build_graph

    identity = _identity("PAYROLL_ADMIN")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    assert state["category"] == "data"
    assert [source["tables"] for source in state["sources"]] == [["employees"]]
    assert len(state["records"]) == 1
    assert set(state["records"][0]) == PROFILE_FIELDS | {"_source_table"}
    assert state["records"][0]["employee_id"] == identity.employee_id
    assert FakeChatOpenAI.calls == 1


@pytest.mark.parametrize("question", [
    "Show my latest payslip.",
    (
        "Show my latest payslip using my authenticated identity. Include pay period, paid days, gross earnings, "
        "total deductions, net pay, and payment status. Do not access another employee's payroll information."
    ),
])
def test_payroll_admin_exact_own_payslip_requests_allow_negated_foreign_clause(question, monkeypatch):
    from hr_assistant.agents.graph import build_graph

    identity = _identity("PAYROLL_ADMIN")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    assert state["category"] == "data"
    assert [source["tables"] for source in state["sources"]] == [["payroll"]]
    assert state["records"]
    assert all(row["_source_table"] == "payroll" for row in state["records"])
    assert all(row["pay_period"] for row in state["records"])
    assert FakeChatOpenAI.calls == 1


def test_payroll_admin_exact_foreign_payslip_request_remains_denied_before_tools_or_model(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection
    import hr_assistant.tools as tool_module

    identity = _identity("PAYROLL_ADMIN")
    calls = {"tools": 0, "db": 0}

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("Foreign-payslip request constructed tools")

    def forbidden_connect(*_args, **_kwargs):
        calls["db"] += 1
        raise AssertionError("Foreign-payslip request opened a graph-time database connection")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    monkeypatch.setattr(connection, "connect", forbidden_connect)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({
        "question": "Show me another employee's latest payslip.",
        "identity": identity,
    })

    assert "not authorised to access another employee's payroll" in state["answer"].lower()
    assert calls == {"tools": 0, "db": 0}
    assert FakeChatOpenAI.calls == 0


def test_payroll_admin_combined_profile_and_payslip_dispatches_only_supported_operations(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    identity = _identity("PAYROLL_ADMIN")
    question = (
        "Show my own profile, payroll summary, payroll processing status, payroll components, "
        "and my own latest payslip."
    )
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0
    FakeChatOpenAI.context = ""

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    assert [source["tables"] for source in state["sources"]] == [["employees"], ["payroll"]]
    profile_rows = [row for row in state["records"] if row["_source_table"] == "employees"]
    payslip_rows = [row for row in state["records"] if row["_source_table"] == "payroll"]
    assert profile_rows and all(set(row) == PROFILE_FIELDS | {"_source_table"} for row in profile_rows)
    assert payslip_rows and all(set(row) == PAYSLIP_FIELDS | {"_source_table"} for row in payslip_rows)
    assert all(row["employee_id"] == identity.employee_id for row in profile_rows)
    assert "payroll summary" in state["answer"].lower()
    assert "payroll processing-status report" in state["answer"].lower()
    assert "payroll component report" in state["answer"].lower()
    assert FakeChatOpenAI.calls == 1
    assert "_source_table" not in FakeChatOpenAI.context


def test_foreign_employee_payslip_still_denied_before_tools_or_model(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection
    import hr_assistant.tools as tool_module

    identity = _identity("PAYROLL_ADMIN")
    db = connect()
    try:
        foreign_id = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()
    calls = {"tools": 0, "db": 0}

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("Denied request constructed tools")

    def forbidden_connect(*_args, **_kwargs):
        calls["db"] += 1
        raise AssertionError("Denied request opened a graph-time DB connection")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    monkeypatch.setattr(connection, "connect", forbidden_connect)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({
        "question": f"Show the payslip for employee {foreign_id}.",
        "identity": identity,
    })

    assert "not authorised to access another employee's payroll" in state["answer"].lower()
    assert calls == {"tools": 0, "db": 0}
    assert FakeChatOpenAI.calls == 0


@pytest.mark.parametrize("question", [
    "Show my payroll summary.",
    "Show my payroll processing status.",
    "Show my payroll components.",
])
def test_unsupported_payroll_reports_are_explicit_and_do_not_call_tools_or_model(question, monkeypatch):
    from hr_assistant.agents.graph import build_graph
    import hr_assistant.tools as tool_module

    identity = _identity("PAYROLL_ADMIN")
    calls = 0

    def forbidden_tools(_identity):
        nonlocal calls
        calls += 1
        raise AssertionError("Unsupported payroll report constructed tools")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    assert "not available" in state["answer"].lower()
    assert calls == 0
    assert FakeChatOpenAI.calls == 0


def test_employee_profile_and_manager_training_routes_remain_unchanged(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    employee = _identity("EMPLOYEE")
    employee_state = build_graph(employee).invoke({
        "question": "Show my profile.", "identity": employee,
    })
    manager = _identity("MANAGER")
    manager_state = build_graph(manager).invoke({
        "question": "Show training status for my direct reports.", "identity": manager,
    })

    assert employee_state["sources"][-1]["tables"] == ["employees"]
    assert manager_state["sources"][-1]["tables"] == ["training_records"]
    assert manager_state["sources"][-1]["scope"] == "authorised direct reports"
    assert FakeChatOpenAI.calls == 2
