import asyncio
import json
from types import SimpleNamespace

import pytest

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.security.identity import AuthorizationError


class FakeChatOpenAI:
    calls = 0

    def __init__(self, **_kwargs):
        pass

    def invoke(self, _messages):
        type(self).calls += 1
        return SimpleNamespace(content="Synthetic verified test response.")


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


MANAGER_SELF_PROFILE_QUESTION = (
    "Show my own employee profile using my authenticated Manager identity. Include my employee ID, name, department, "
    "designation and manager role. Do not access another employee's private information."
)


def test_payroll_admin_cross_employee_payslip_fails_before_payroll_select():
    identity = _identity("PAYROLL_ADMIN")
    db = connect()
    try:
        target = db.execute(
            "SELECT p.employee_id FROM payroll p WHERE p.employee_id<>? ORDER BY p.employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
        statements = []
        db.set_trace_callback(statements.append)
        repo = HRRepository(db)

        with pytest.raises(AuthorizationError):
            repo.latest_payslip(identity, target)
        assert not any("FROM payroll" in statement for statement in statements)

        own = repo.latest_payslip(identity)
        assert own is None or isinstance(own, dict)
    finally:
        db.close()


def test_payroll_admin_langchain_tool_denies_foreign_payslip(monkeypatch):
    import hr_assistant.tools as tool_module

    identity = _identity("PAYROLL_ADMIN")
    db = connect()
    try:
        target = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    statements = []
    real_connect = tool_module.connect

    def traced_connect(*args, **kwargs):
        connection = real_connect(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(tool_module, "connect", traced_connect)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    tools = {item.name: item for item in tool_module.make_tools(identity)}

    with pytest.raises(AuthorizationError):
        tools["latest_payslip"].invoke({"employee_id": target})
    assert not any("FROM payroll" in statement for statement in statements)


def test_payroll_admin_api_denial_precedes_tool_and_payroll_query(monkeypatch):
    from fastapi.testclient import TestClient
    from hr_assistant import main
    import hr_assistant.tools as tool_module

    identity = _identity("PAYROLL_ADMIN")
    db = connect()
    try:
        target = db.execute(
            "SELECT employee_id FROM payroll WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    calls = {"tools": 0}

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("Unauthorized API request constructed LangChain tools")

    monkeypatch.setattr(main.settings, "openai_api_key", "test-key")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    FakeChatOpenAI.calls = 0

    response = TestClient(main.app).post(
        "/chat",
        headers={"X-Demo-User": identity.username},
        json={"question": f"Show the payslip for employee {target}."},
    )

    assert response.status_code == 200
    assert "not authorised" in response.json()["answer"].lower()
    assert calls["tools"] == 0
    assert FakeChatOpenAI.calls == 0


def test_manager_out_of_scope_graph_request_has_zero_db_tool_and_model_calls(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection as connection_module
    from langchain_openai import ChatOpenAI
    import hr_assistant.tools as tool_module

    manager = _identity("MANAGER")
    db = connect()
    try:
        outsider = db.execute(
            "SELECT employee_id FROM employees WHERE manager_id IS NOT NULL AND manager_id<>? ORDER BY employee_id LIMIT 1",
            (manager.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    counters = {"db": 0, "tools": 0}

    def forbidden_connect(*_args, **_kwargs):
        counters["db"] += 1
        raise AssertionError("Unauthorized graph target opened a database connection")

    def forbidden_tools(_identity):
        counters["tools"] += 1
        raise AssertionError("Unauthorized graph target constructed tools")

    monkeypatch.setattr(connection_module, "connect", forbidden_connect)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": f"What is the leave balance for employee {outsider}?",
        "identity": manager,
    })

    assert "not authorised" in state.get("answer", "").lower()
    assert counters == {"db": 0, "tools": 0}
    assert FakeChatOpenAI.calls == 0


def test_manager_unknown_named_private_target_is_denied_before_tool_or_db(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection as connection_module
    import hr_assistant.tools as tool_module

    manager = _identity("MANAGER")
    counters = {"db": 0, "tools": 0}
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(connection_module, "connect", lambda: counters.__setitem__("db", counters["db"] + 1))
    monkeypatch.setattr(tool_module, "make_tools", lambda _identity: counters.__setitem__("tools", counters["tools"] + 1))
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": "What is the leave balance for Unknown Sample?",
        "identity": manager,
    })

    assert "not authorised" in state.get("answer", "").lower()
    assert counters == {"db": 0, "tools": 0}
    assert FakeChatOpenAI.calls == 0


def test_manager_direct_report_payroll_is_denied_before_tool_or_db(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection as connection_module
    import hr_assistant.tools as tool_module

    manager = _identity("MANAGER")
    report = next(iter(manager.direct_report_ids))
    counters = {"db": 0, "tools": 0}

    def forbidden_connect(*_args, **_kwargs):
        counters["db"] += 1
        raise AssertionError("Out-of-scope payroll request opened a database connection")

    def forbidden_tools(_identity):
        counters["tools"] += 1
        raise AssertionError("Out-of-scope payroll request constructed tools")

    monkeypatch.setattr(connection_module, "connect", forbidden_connect)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": f"Show the payslip for employee {report}.",
        "identity": manager,
    })

    assert "not authorised" in state.get("answer", "").lower()
    assert counters == {"db": 0, "tools": 0}
    assert FakeChatOpenAI.calls == 0


def test_manager_direct_report_leave_remains_available_through_graph(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    import hr_assistant.tools as tool_module

    manager = _identity("MANAGER")
    db = connect()
    try:
        report = next(iter(manager.direct_report_ids))
    finally:
        db.close()

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    invocations = []
    from langchain_core.tools import BaseTool
    original_invoke = BaseTool.invoke

    def recording_invoke(tool, *args, **kwargs):
        invocations.append(tool.name)
        return original_invoke(tool, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", recording_invoke)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": f"What is the leave balance for employee {report}?",
        "identity": manager,
    })

    assert "leave_balance" in invocations
    assert state.get("records")
    assert FakeChatOpenAI.calls == 1


def test_manager_named_direct_report_is_resolved_to_single_employee(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    manager = _identity("MANAGER")
    assert manager.direct_reports
    report_name, report_id = manager.direct_reports[0]
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": f"What is the leave balance for {report_name}?",
        "identity": manager,
    })

    assert state.get("records")
    assert {row.get("employee_id") for row in state["records"]} == {report_id}
    assert FakeChatOpenAI.calls == 1


def test_manager_own_leave_balance_uses_authenticated_identity_target(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from langchain_core.tools import BaseTool

    manager = _identity("MANAGER")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    invoked_targets = []
    original_invoke = BaseTool.invoke

    def recording_invoke(tool, input, *args, **kwargs):
        if tool.name == "leave_balance":
            invoked_targets.append(input.get("employee_id"))
        return original_invoke(tool, input, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", recording_invoke)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": "Show my own leave balance.",
        "identity": manager,
    })

    assert invoked_targets == [manager.employee_id]
    assert state.get("records")
    assert all(row.get("employee_id") == manager.employee_id for row in state["records"])
    assert FakeChatOpenAI.calls == 1


@pytest.mark.parametrize(
    "question",
    [
        MANAGER_SELF_PROFILE_QUESTION,
        "Show my own profile including my department.",
        "Do not access another employee's private information. Show my own profile.",
    ],
)
def test_manager_own_profile_uses_authenticated_profile_not_team_route(monkeypatch, question):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.agents.workflow_security import resolved_employee_ids

    manager = _identity("MANAGER")
    assert resolved_employee_ids(question, manager) == [manager.employee_id]
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({"question": question, "identity": manager})

    assert state.get("records")
    assert len(state["records"]) == 1
    assert state["records"][0].get("employee_id") == manager.employee_id
    assert FakeChatOpenAI.calls == 1


def test_manager_own_profile_plus_foreign_salary_denied_before_tool_or_db(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    from hr_assistant.database import connection as connection_module
    import hr_assistant.tools as tool_module

    manager = _identity("MANAGER")
    calls = {"db": 0, "tools": 0}

    def forbidden_connect(*_args, **_kwargs):
        calls["db"] += 1
        raise AssertionError("Mixed cross-employee prompt opened a database connection")

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("Mixed cross-employee prompt constructed tools")

    monkeypatch.setattr(connection_module, "connect", forbidden_connect)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": "Show my own profile and another employee's salary.",
        "identity": manager,
    })

    assert "not authorised" in state.get("answer", "").lower()
    assert calls == {"db": 0, "tools": 0}
    assert FakeChatOpenAI.calls == 0


def test_manager_team_leave_balances_only_fetch_actual_direct_reports(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    manager = _identity("MANAGER")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({
        "question": "Show leave balances for my direct reports.",
        "identity": manager,
    })

    ids = {row.get("employee_id") for row in state.get("records", [])}
    assert ids
    assert manager.employee_id not in ids
    assert ids <= set(manager.direct_report_ids)
    assert all(row.get("employee") for row in state["records"])
    assert FakeChatOpenAI.calls == 1


def test_manager_training_tool_returns_only_actual_direct_report_rows():
    manager = _identity("MANAGER")
    db = connect()
    try:
        repo = HRRepository(db)
        rows = repo.manager_training(manager)
        expected_count = db.execute(
            "SELECT count(*) FROM training_records t JOIN employees e USING(employee_id) "
            "WHERE e.manager_id=?", (manager.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    assert len(rows) == expected_count
    assert rows
    assert all(row["employee_id"] in manager.direct_report_ids for row in rows)
    assert all(row.get("status") and row.get("course_name") for row in rows)


def test_manager_team_leave_history_excludes_own_rows():
    manager = _identity("MANAGER")
    db = connect()
    try:
        repo = HRRepository(db)
        rows = repo.leave_history(manager)
        expected_count = db.execute(
            "SELECT count(*) FROM leave_applications a JOIN employees e USING(employee_id) "
            "WHERE e.manager_id=?", (manager.employee_id,),
        ).fetchone()[0]
    finally:
        db.close()

    ids = {row.get("employee_id") for row in rows}
    assert len(rows) == expected_count
    assert ids
    assert manager.employee_id not in ids
    assert ids <= set(manager.direct_report_ids)
    assert all(row.get("employee") for row in rows)


@pytest.mark.parametrize("target", ["DFS1035", "DFS1037"])
def test_hr_admin_target_profile_routes_through_authorized_profile_tool(monkeypatch, target):
    from hr_assistant.agents.graph import build_graph
    from langchain_core.tools import BaseTool

    admin = _identity("HR_ADMIN")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    targets = []
    original_invoke = BaseTool.invoke

    def record_profile_tool(tool, input, *args, **kwargs):
        if tool.name == "employee_profile":
            targets.append(input.get("employee_id"))
        return original_invoke(tool, input, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", record_profile_tool)
    FakeChatOpenAI.calls = 0
    state = build_graph(admin).invoke({
        "question": f"Show the profile for employee {target}.",
        "identity": admin,
    })

    assert targets == [target]
    assert state.get("records")
    assert state["records"][0].get("employee_id") == target
    assert FakeChatOpenAI.calls == 1


def test_employee_cannot_use_hr_profile_tool_for_foreign_target_before_employee_read(monkeypatch):
    identity = _identity("EMPLOYEE")
    db = connect()
    try:
        target = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (identity.employee_id,),
        ).fetchone()[0]
        statements = []
        db.set_trace_callback(statements.append)
        with pytest.raises(AuthorizationError):
            HRRepository(db).employee_profile(identity, target)
        assert not any("FROM employees WHERE employee_id" in item for item in statements)
    finally:
        db.close()


@pytest.mark.parametrize("role", ["MANAGER", "HR_ADMIN"])
def test_handbook_policy_wording_does_not_route_to_data_analyst(monkeypatch, role):
    import hr_assistant.tools as tool_module
    from hr_assistant.agents.graph import build_graph
    from langchain_core.tools import BaseTool

    identity = _identity(role)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(tool_module, "search", lambda *_args, **_kwargs: [])
    invocations = []
    original_invoke = BaseTool.invoke

    def record_tool(tool, *args, **kwargs):
        invocations.append(tool.name)
        return original_invoke(tool, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", record_tool)
    FakeChatOpenAI.calls = 0
    state = build_graph(identity).invoke({
        "question": "What is the annual leave balance policy?",
        "identity": identity,
    })

    assert "handbook_search" in invocations
    assert "leave_balance" not in invocations
    assert not state.get("records")
    assert FakeChatOpenAI.calls == 0


def _mcp_rows(result):
    rows = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            try:
                item = json.loads(text)
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(item, dict):
                rows.append(item)
    return rows


@pytest.mark.parametrize("role", ["EMPLOYEE", "MANAGER", "HR_ADMIN", "PAYROLL_ADMIN"])
def test_actual_stdio_mcp_own_tools_return_only_authenticated_principal_records(role):
    from hr_assistant.mcp.client import call_tool, list_tools

    identity = _identity(role)

    async def scenario():
        tools = await list_tools(identity)
        assert {tool.name for tool in tools} == {"own_leave_balance", "own_latest_payslip"}
        assert all("employee_id" not in str(tool.inputSchema) for tool in tools)

        leave_result = await call_tool(identity, "own_leave_balance", {})
        payslip_result = await call_tool(identity, "own_latest_payslip", {})
        assert not leave_result.isError
        assert not payslip_result.isError
        leave_rows = _mcp_rows(leave_result)
        assert leave_rows
        if role == "EMPLOYEE":
            # Employee's allowlist intentionally omits employee_id from leave rows.
            assert all("employee_id" not in row for row in leave_rows)
        else:
            assert {row.get("employee_id") for row in leave_rows} == {identity.employee_id}

    asyncio.run(scenario())
