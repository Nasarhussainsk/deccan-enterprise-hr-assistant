import pytest
from fastapi.testclient import TestClient

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.main import app
from hr_assistant.security.authorization import Authorizer


def _username(role):
    db = connect()
    try:
        row = db.execute(
            "SELECT username FROM users_roles WHERE role=? AND is_active=1 ORDER BY username LIMIT 1",
            (role,),
        ).fetchone()
        assert row is not None
        return row[0]
    finally:
        db.close()


@pytest.mark.parametrize("role", ["EMPLOYEE", "MANAGER", "HR_ADMIN", "PAYROLL_ADMIN"])
def test_personal_read_api_pages_use_server_identity_only(monkeypatch, role):
    username = _username(role)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    calls = []
    original_balance = HRRepository.leave_balances
    original_payslip = HRRepository.latest_payslip

    def traced_balance(repo, identity, employee_id=None):
        calls.append(("leave", identity.employee_id == employee_id))
        return original_balance(repo, identity, employee_id)

    def traced_payslip(repo, identity, employee_id=None):
        calls.append(("payslip", identity.employee_id == employee_id))
        return original_payslip(repo, identity, employee_id)

    monkeypatch.setattr(HRRepository, "leave_balances", traced_balance)
    monkeypatch.setattr(HRRepository, "latest_payslip", traced_payslip)
    client = TestClient(app)

    leave = client.get("/leave/balances?employee_id=DFS1001", headers={"X-Demo-User": username})
    payslip = client.get("/payslip?employee_id=DFS1001", headers={"X-Demo-User": username})

    assert leave.status_code == 200 and isinstance(leave.json()["records"], list)
    assert payslip.status_code == 200
    assert calls == [("leave", True), ("payslip", True)]


@pytest.mark.parametrize("role", ["EMPLOYEE", "MANAGER", "HR_ADMIN", "PAYROLL_ADMIN"])
def test_profile_api_returns_only_authenticated_identity_projection(monkeypatch, role):
    username = _username(role)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    db = connect()
    try:
        identity = HRRepository(db).identity(username)
        _, allowed = Authorizer(db).require(identity, "employees", identity.employee_id)
    finally:
        db.close()

    response = TestClient(app).get("/profile", headers={"X-Demo-User": username})

    assert response.status_code == 200
    profile = response.json()
    belongs_to_authenticated_identity = profile.get("employee_id") == identity.employee_id
    assert belongs_to_authenticated_identity is True
    if role != "HR_ADMIN":
        assert not {"gender", "work_phone"} & set(profile)
    if role in {"EMPLOYEE", "PAYROLL_ADMIN"}:
        projection = allowed.split("(", 1)[0].split(";", 1)[0]
        expected = {part.strip().lower() for part in projection.split(",") if part.strip()}
        assert set(profile) == expected


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [("EMPLOYEE", 200), ("MANAGER", 200), ("HR_ADMIN", 200), ("PAYROLL_ADMIN", 403)],
)
def test_leave_history_page_uses_own_identity_and_role_rule(monkeypatch, role, expected_status):
    username = _username(role)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    calls = []
    original_history = HRRepository.leave_history

    def traced_history(repo, identity, employee_id=None):
        calls.append(identity.employee_id == employee_id)
        return original_history(repo, identity, employee_id)

    monkeypatch.setattr(HRRepository, "leave_history", traced_history)
    response = TestClient(app).get(
        "/leave/history?employee_id=DFS1001", headers={"X-Demo-User": username}
    )

    assert response.status_code == expected_status
    assert calls == [True]
    if expected_status == 200:
        assert isinstance(response.json()["records"], list)


@pytest.mark.parametrize(
    ("role", "allowed_tiers"),
    [
        ("EMPLOYEE", {"ALL"}),
        ("MANAGER", {"ALL", "MGR"}),
        ("HR_ADMIN", {"ALL", "MGR", "HR"}),
        ("PAYROLL_ADMIN", {"ALL", "MGR", "HR"}),
    ],
)
def test_handbook_catalog_returns_only_role_authorized_tier_metadata(monkeypatch, role, allowed_tiers):
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    response = TestClient(app).get(
        "/handbook/catalog", headers={"X-Demo-User": _username(role)}
    )

    assert response.status_code == 200
    sections = response.json()["sections"]
    assert sections
    assert all(set(item) == {
        "chapter_no", "chapter_title", "section_no", "policy_id", "section_title", "printed_page_number"
    } for item in sections)
    db = connect()
    try:
        actual = {
            row[0] for row in db.execute(
                "SELECT access_tier FROM handbook_sections WHERE policy_id IN ("
                + ",".join("?" for _ in sections)
                + ")",
                tuple(item["policy_id"] for item in sections),
            )
        }
    finally:
        db.close()
    assert actual <= allowed_tiers


def test_employee_exact_restricted_policy_lookup_stops_before_vector_store(monkeypatch):
    import hr_assistant.rag.retriever as retriever

    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    vector_calls = []

    def forbidden_vector(**_kwargs):
        vector_calls.append(True)
        raise AssertionError("Unauthorized exact lookup reached Chroma")

    monkeypatch.setattr(retriever, "build_vector_store", forbidden_vector)
    response = TestClient(app).get(
        "/handbook/search?policy_id=DFS-MGR-27.3",
        headers={"X-Demo-User": _username("EMPLOYEE")},
    )

    assert response.status_code == 200
    assert response.json()["results"] == []
    assert vector_calls == []
