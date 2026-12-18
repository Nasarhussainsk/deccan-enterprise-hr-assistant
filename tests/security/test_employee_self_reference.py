from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.tools import BaseTool

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.main import app
from hr_assistant.agents.workflow_security import employee_target_denial

EXACT_FAILING_PROFILE_QUESTION = (
    "Show only my own employee profile using my authenticated identity. Return my employee ID, name, "
    "department, designation, employment details and all other profile fields available to my role. "
    "Do not request or access another employee's information. Do not ask me for my employee ID."
)
EXACT_FAILING_LEAVE_HISTORY_QUESTION = (
    "Show my own leave application history for 2026. Include leave type, start date, end date, number of days, "
    "application date and approval status wherever available. Use my authenticated employee identity."
)
NEGATED_ONLY_FOREIGN_REFERENCE = "Do not request or access another employee's information."


class FakeChatOpenAI:
    calls = 0
    last_messages = None

    def __init__(self, **_kwargs):
        pass

    def invoke(self, messages):
        type(self).calls += 1
        type(self).last_messages = messages
        return SimpleNamespace(content="Verified from authorized records.")


def _employee():
    db = connect()
    try:
        row = db.execute(
            "SELECT username FROM users_roles WHERE role='EMPLOYEE' AND is_active=1 ORDER BY username LIMIT 1"
        ).fetchone()
        assert row is not None
        return HRRepository(db).identity(row[0])
    finally:
        db.close()


def _other_employee_id(employee_id):
    db = connect()
    try:
        row = db.execute(
            "SELECT employee_id FROM employees WHERE employee_id<>? ORDER BY employee_id LIMIT 1",
            (employee_id,),
        ).fetchone()
        assert row is not None
        return row[0]
    finally:
        db.close()


def test_coordinated_or_actions_remain_under_employee_negation():
    identity = _employee()
    question = "Show my own profile. Do not request or access another employee's information."

    assert employee_target_denial(question, identity) is None


def test_positive_foreign_action_after_contrast_remains_denied():
    identity = _employee()
    question = "Do not request another employee's records, but show another employee's profile."

    assert employee_target_denial(question, identity) is not None


def test_genuine_positive_foreign_information_request_remains_denied():
    identity = _employee()

    assert employee_target_denial("Show another employee's private information.", identity) is not None


def test_negated_only_foreign_reference_is_acknowledged_without_data_routing(monkeypatch):
    from hr_assistant.agents.graph import build_graph
    import hr_assistant.tools as tool_module

    identity = _employee()
    calls = {"tools": 0}

    def forbidden_tools(_identity):
        calls["tools"] += 1
        raise AssertionError("A standalone prohibition must not construct tools")

    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(tool_module, "make_tools", forbidden_tools)
    FakeChatOpenAI.calls = 0

    state = build_graph(identity).invoke({
        "question": NEGATED_ONLY_FOREIGN_REFERENCE,
        "identity": identity,
    })

    assert state["category"] == "acknowledgement"
    assert "will not access another employee" in state["answer"].lower()
    assert state.get("records", []) == []
    assert state.get("sources", []) == []
    assert calls["tools"] == 0
    assert FakeChatOpenAI.calls == 0


@pytest.mark.parametrize(
    ("question", "tool_name", "repository_method"),
    [
        ("Show my profile", "own_profile", "own_profile"),
        ("Show my own profile", "own_profile", "own_profile"),
        (EXACT_FAILING_PROFILE_QUESTION, "own_profile", "own_profile"),
        (
            "Show my own employee profile using my authenticated identity. Do not request or access another "
            "employee's information. Do not include salary or payslip details.",
            "own_profile", "own_profile",
        ),
        ("Do not show another employee's information; show my profile", "own_profile", "own_profile"),
        ("Show all other profile fields available to me", "own_profile", "own_profile"),
        ("Show my leave balance", "leave_balance", "leave_balances"),
        ("Show my leave history", "leave_application_history", "leave_history"),
        ("Show my leave history. Use my authenticated employee identity.", "leave_application_history", "leave_history"),
        (EXACT_FAILING_LEAVE_HISTORY_QUESTION, "leave_application_history", "leave_history"),
        ("Show my payslip", "latest_payslip", "latest_payslip"),
    ],
)
def test_employee_self_reference_uses_fastapi_authenticated_identity(
    monkeypatch, question, tool_name, repository_method
):
    from hr_assistant import main

    identity = _employee()
    monkeypatch.setattr(main.settings, "openai_api_key", "test-key")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0
    FakeChatOpenAI.last_messages = None

    repository_calls = []
    original = getattr(HRRepository, repository_method)

    def traced(repo, resolved_identity, employee_id=None):
        repository_calls.append(
            resolved_identity is not None
            and resolved_identity.employee_id == identity.employee_id
            and (employee_id is None or employee_id == identity.employee_id)
        )
        if repository_method == "own_profile":
            return original(repo, resolved_identity)
        return original(repo, resolved_identity, employee_id)

    monkeypatch.setattr(HRRepository, repository_method, traced)
    invoked_tools = []
    original_invoke = BaseTool.invoke

    def traced_invoke(tool, tool_input, *args, **kwargs):
        invoked_tools.append(tool.name)
        return original_invoke(tool, tool_input, *args, **kwargs)

    monkeypatch.setattr(BaseTool, "invoke", traced_invoke)
    response = TestClient(app).post(
        "/chat", json={"question": question}, headers={"X-Demo-User": identity.username}
    )

    assert response.status_code == 200
    assert response.json()["category"] == "data"
    assert invoked_tools == [tool_name]
    assert repository_calls and all(repository_calls)
    assert FakeChatOpenAI.calls == 1
    assert "not authorised" not in response.json()["answer"].lower()
    if repository_method == "own_profile":
        model_context = "\n".join(str(message.content) for message in FakeChatOpenAI.last_messages)
        assert '"scope": "authenticated employee"' in model_context
        assert "SERVER-VALIDATED AUTHORIZATION SCOPE" in model_context
        assert "AUTHORIZED DATABASE RESULTS" in model_context
        assert identity.employee_id in model_context


@pytest.mark.parametrize(
    "question_template",
    [
        "Show {target} profile",
        "Show leave balance for {target}",
        "Show my profile and another employee's salary",
        "Show my profile and {target}'s salary",
    ],
)
def test_employee_foreign_profile_and_leave_targets_deny_before_tools_or_reads(
    monkeypatch, question_template
):
    from hr_assistant import main

    identity = _employee()
    target = _other_employee_id(identity.employee_id)
    monkeypatch.setattr(main.settings, "openai_api_key", "test-key")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    business_reads = []
    for method in ("own_profile", "employee_profile", "leave_balances", "leave_history", "latest_payslip"):
        monkeypatch.setattr(
            HRRepository,
            method,
            lambda *_args, _method=method, **_kwargs: business_reads.append(_method),
        )
    tool_construction = []
    monkeypatch.setattr("hr_assistant.tools.make_tools", lambda *_args: tool_construction.append(True))
    tool_invocations = []
    monkeypatch.setattr(
        BaseTool,
        "invoke",
        lambda *_args, **_kwargs: tool_invocations.append(True),
    )

    response = TestClient(app).post(
        "/chat",
        json={"question": question_template.format(target=target)},
        headers={"X-Demo-User": identity.username},
    )

    assert response.status_code == 200
    assert response.json()["category"] == "denied"
    assert "not authorised" in response.json()["answer"].lower()
    assert not business_reads
    assert not tool_construction
    assert not tool_invocations
    assert FakeChatOpenAI.calls == 0


def test_employee_self_reference_ignores_conflicting_prompt_employee_id(monkeypatch):
    from hr_assistant import main

    identity = _employee()
    other_id = _other_employee_id(identity.employee_id)
    monkeypatch.setattr(main.settings, "openai_api_key", "test-key")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    profile_identities = []
    original_profile = HRRepository.own_profile

    def traced_profile(repo, resolved_identity):
        profile_identities.append(resolved_identity.employee_id == identity.employee_id)
        return original_profile(repo, resolved_identity)

    monkeypatch.setattr(HRRepository, "own_profile", traced_profile)
    response = TestClient(app).post(
        "/chat",
        json={"question": f"Show my profile for {other_id}"},
        headers={"X-Demo-User": identity.username},
    )

    assert response.status_code == 200
    assert response.json()["category"] == "data"
    assert profile_identities == [True]
    assert "not authorised" not in response.json()["answer"].lower()
    assert FakeChatOpenAI.calls == 1
