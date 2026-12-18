from types import SimpleNamespace

import pytest

from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.security.identity import AuthorizationError, Identity


TRAINING_FIELDS = {"employee_id", "course_code", "cycle", "due_date", "completed_on", "status"}
PERFORMANCE_FIELDS = {"employee_id", "cycle", "rating", "rating_label", "rated_on"}


class FakeChatOpenAI:
    calls = 0
    context = ""

    def __init__(self, **_kwargs):
        pass

    def invoke(self, messages):
        type(self).calls += 1
        type(self).context = messages[-1].content
        return SimpleNamespace(content="Authorized HR records were reviewed.")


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


@pytest.mark.parametrize(
    ("method", "fields", "table"),
    [
        ("hr_admin_training_records", TRAINING_FIELDS, "training_records"),
        ("hr_admin_performance_ratings", PERFORMANCE_FIELDS, "performance_ratings"),
    ],
)
def test_hr_admin_repository_returns_fixed_projection(method, fields, table):
    identity = _identity("HR_ADMIN")
    db = connect()
    try:
        statements = []
        db.set_trace_callback(statements.append)
        records = getattr(HRRepository(db), method)(identity)
    finally:
        db.close()

    assert records
    assert all(set(record) == fields for record in records)
    query = next(statement for statement in statements if f"FROM {table}" in statement)
    projection = query.split("FROM", 1)[0].split("SELECT", 1)[1]
    assert {column.strip() for column in projection.split(",")} == fields


@pytest.mark.parametrize("role", ["EMPLOYEE", "MANAGER", "PAYROLL_ADMIN"])
@pytest.mark.parametrize("method,table", [
    ("hr_admin_training_records", "training_records"),
    ("hr_admin_performance_ratings", "performance_ratings"),
])
def test_non_hr_roles_are_denied_before_target_table_read(role, method, table):
    identity = _identity(role)
    db = connect()
    try:
        statements = []
        db.set_trace_callback(statements.append)
        with pytest.raises(AuthorizationError):
            getattr(HRRepository(db), method)(identity)
    finally:
        db.close()

    assert not any(f"FROM {table}" in statement for statement in statements)


def test_hr_admin_repository_operations_return_empty_results_when_no_rows_exist():
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE access_rules(role TEXT, table_name TEXT, scope TEXT, allowed_columns TEXT);
        INSERT INTO access_rules VALUES ('HR_ADMIN','training_records','all',NULL);
        INSERT INTO access_rules VALUES ('HR_ADMIN','performance_ratings','all',NULL);
        CREATE TABLE training_records(employee_id TEXT, course_code TEXT, cycle TEXT,
                                      due_date TEXT, completed_on TEXT, status TEXT);
        CREATE TABLE performance_ratings(employee_id TEXT, cycle TEXT, rating INTEGER,
                                         rating_label TEXT, rated_on TEXT);
    """)
    identity = Identity("synthetic-hr", "synthetic-hr", "DFS0000", "HR_ADMIN", "HR")
    try:
        repository = HRRepository(db)
        assert repository.hr_admin_training_records(identity) == []
        assert repository.hr_admin_performance_ratings(identity) == []
    finally:
        db.close()


def test_hr_admin_tools_take_no_user_selected_employee_target(monkeypatch):
    from hr_assistant.tools import make_tools

    identity = _identity("HR_ADMIN")
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    tools = {tool.name: tool for tool in make_tools(identity)}
    assert tools["hr_admin_training_records"].args == {}
    assert tools["hr_admin_performance_ratings"].args == {}


def test_hr_admin_graph_routes_both_reads_and_validates_scope_before_model(monkeypatch):
    from hr_assistant.agents.graph import build_graph

    identity = _identity("HR_ADMIN")
    question = "Show HR training records and performance ratings."
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setattr(HRRepository, "audit", lambda *_args, **_kwargs: None)
    FakeChatOpenAI.calls = 0
    FakeChatOpenAI.context = ""

    state = build_graph(identity).invoke({"question": question, "identity": identity})

    assert state["category"] == "data"
    assert FakeChatOpenAI.calls == 1
    assert {source.get("operation") for source in state["sources"]} == {
        "hr_admin_training_records", "hr_admin_performance_ratings"
    }
    rows = state["records"]
    training_rows = [row for row in rows if row.get("_source_table") == "training_records"]
    performance_rows = [row for row in rows if row.get("_source_table") == "performance_ratings"]
    assert training_rows and all(set(row) == TRAINING_FIELDS | {"_source_table"} for row in training_rows)
    assert performance_rows and all(set(row) == PERFORMANCE_FIELDS | {"_source_table"} for row in performance_rows)
    assert '"training_records"' in FakeChatOpenAI.context
    assert '"performance_ratings"' in FakeChatOpenAI.context
    assert not any(field in FakeChatOpenAI.context for field in (
        "increment_pct", "goal_delivery_score", "values_conduct_score", "email", "salary", "phone"
    ))


def test_non_hr_scope_cannot_validate_hr_admin_source_evidence():
    from hr_assistant.agents.workflow_security import validate_evidence_before_llm

    manager = _identity("MANAGER")
    record = {
        "employee_id": "DFS0001", "course_code": "SYNTHETIC", "cycle": "FY2026",
        "due_date": "2026-12-31", "completed_on": None, "status": "Completed",
        "_source_table": "training_records",
    }
    source = {
        "kind": "database",
        "source": "Deccan HR sample database (snapshot 2026-12-07)",
        "tables": ["training_records"],
        "record_period": ["FY2026"],
        "scope": "HR_ADMIN all-row rule",
        "operation": "hr_admin_training_records",
    }

    with pytest.raises(PermissionError):
        validate_evidence_before_llm(manager, [], [record], [source])


def test_hr_admin_evidence_with_extra_fields_is_rejected_before_model():
    from hr_assistant.agents.workflow_security import validate_evidence_before_llm

    identity = _identity("HR_ADMIN")
    record = {
        "employee_id": "DFS0001", "course_code": "SYNTHETIC", "cycle": "FY2026",
        "due_date": "2026-12-31", "completed_on": None, "status": "Completed",
        "email": "not-a-real-address", "_source_table": "training_records",
    }
    source = {
        "kind": "database",
        "source": "Deccan HR sample database (snapshot 2026-12-07)",
        "tables": ["training_records"],
        "record_period": ["FY2026"],
        "scope": "HR_ADMIN all-row rule",
        "operation": "hr_admin_training_records",
    }

    with pytest.raises(PermissionError):
        validate_evidence_before_llm(identity, [], [record], [source])


def test_manager_training_operation_remains_available_and_hr_only_reads_are_denied():
    manager = _identity("MANAGER")
    db = connect()
    try:
        repository = HRRepository(db)
        records = repository.manager_training(manager)
        assert records
        assert all(set(record) == {
            "employee_id", "course_name", "cycle", "due_date", "completed_on", "status"
        } for record in records)
        with pytest.raises(AuthorizationError):
            repository.hr_admin_training_records(manager)
        with pytest.raises(AuthorizationError):
            repository.hr_admin_performance_ratings(manager)
    finally:
        db.close()
