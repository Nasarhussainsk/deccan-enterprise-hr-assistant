from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.main import app
from hr_assistant.security.identity import AuthorizationError, Identity


EXPECTED_COLUMNS = {"employee_id", "employee_name", "department_name", "designation"}


class FakeChatOpenAI:
    calls = 0
    messages = None

    def __init__(self, **_kwargs):
        pass

    def invoke(self, messages):
        type(self).calls += 1
        type(self).messages = messages
        return SimpleNamespace(content="Directory results are available from authorized records.")


def _identities():
    db = connect()
    try:
        rows = db.execute(
            "SELECT username FROM users_roles WHERE role='MANAGER' AND is_active=1 ORDER BY username LIMIT 2"
        ).fetchall()
        assert len(rows) == 2
        repo = HRRepository(db)
        return repo.identity(rows[0][0]), repo.identity(rows[1][0])
    finally:
        db.close()


def _report_ids(manager):
    db = connect()
    try:
        return {
            row[0] for row in db.execute(
                "SELECT employee_id FROM employees WHERE manager_id=?", (manager.employee_id,)
            )
        }
    finally:
        db.close()


def test_manager_direct_report_directory_returns_only_fixed_projection():
    manager, _ = _identities()
    db = connect()
    try:
        records = HRRepository(db).manager_direct_report_directory(manager)
    finally:
        db.close()

    assert bool(records)
    assert all(set(record) == EXPECTED_COLUMNS for record in records)
    assert {record["employee_id"] for record in records} == _report_ids(manager)


def test_api_ignores_foreign_manager_id_parameter_and_returns_authenticated_reports(monkeypatch):
    manager, another_manager = _identities()
    expected_ids = _report_ids(manager)
    foreign_manager_report_ids = _report_ids(another_manager)
    assert expected_ids and foreign_manager_report_ids
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)

    response = TestClient(app).get(
        f"/manager/direct-reports?manager_id={another_manager.employee_id}",
        headers={"X-Demo-User": manager.username},
    )

    assert response.status_code == 200
    records = response.json()["records"]
    returned_ids = {record["employee_id"] for record in records}
    assert returned_ids == expected_ids
    assert not returned_ids & foreign_manager_report_ids
    assert all(set(record) == EXPECTED_COLUMNS for record in records)


def test_manager_without_reports_gets_empty_directory():
    db = connect()
    try:
        row = db.execute(
            "SELECT employee_id FROM employees e WHERE NOT EXISTS "
            "(SELECT 1 FROM employees r WHERE r.manager_id=e.employee_id) "
            "ORDER BY employee_id LIMIT 1"
        ).fetchone()
        assert row is not None
        no_report_manager = Identity(
            user_id="synthetic-manager-without-reports",
            username="synthetic-manager-without-reports",
            employee_id=row[0],
            role="MANAGER",
            access_tier="MGR",
        )
        records = HRRepository(db).manager_direct_report_directory(no_report_manager)
    finally:
        db.close()

    assert records == []


def test_non_manager_cannot_call_manager_direct_report_repository_operation():
    db = connect()
    try:
        row = db.execute(
            "SELECT username FROM users_roles WHERE role='EMPLOYEE' AND is_active=1 ORDER BY username LIMIT 1"
        ).fetchone()
        assert row is not None
        employee = HRRepository(db).identity(row[0])
        with pytest.raises(AuthorizationError):
            HRRepository(db).manager_direct_report_directory(employee)
    finally:
        db.close()


def test_manager_graph_lists_reports_with_negated_payroll_fields(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    manager, _ = _identities()
    question = (
        "Show the names, employee IDs, departments and designations of my authorized direct reports. "
        "Use my authenticated Manager identity and the database's direct-report relationship. "
        "Do not show salary, payslip, personal contact details or other private information."
    )
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0

    state = build_graph(manager).invoke({"question": question, "identity": manager})

    assert state.get("category") == "data"
    assert state.get("records")
    assert all(set(record) == EXPECTED_COLUMNS for record in state["records"])
    assert {record["employee_id"] for record in state["records"]} == _report_ids(manager)
    source = state["sources"][-1]
    assert source["operation"] == "manager_direct_report_directory"
    assert source["scope"] == "authorised direct reports"
    assert FakeChatOpenAI.calls == 1


def test_forbidden_payroll_words_do_not_trigger_team_payroll_denial_but_positive_request_does():
    from hr_assistant.agents.workflow_security import graph_authorization_denial

    manager, _ = _identities()
    directory_request = (
        "Show names and designations of my direct reports. Do not show salary or payslip."
    )
    positive_payroll_request = "Show salary and payslip information for my direct reports."

    assert graph_authorization_denial(directory_request, manager) is None
    assert graph_authorization_denial(positive_payroll_request, manager) is not None
