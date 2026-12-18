import json
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from langsmith import Client
from hr_assistant.tracing_privacy import (
    PrivacySafeLangSmithClient,
    invoke_with_privacy_tracing,
    safe_trace_metadata,
    sanitize_run_payload,
    sanitize_trace_payload,
    sanitize_update_payload,
)


def _sensitive_payload():
    return {
        "question": "Show employee DFS9999's payslip and leave history",
        "identity": {
            "user_id": "user-secret-991",
            "employee_id": "DFS9999",
            "username": "private.username",
            "name": "Synthetic Person Name",
            "email": "private.person@example.invalid",
            "phone": "+1-555-0100",
            "direct_report_ids": ["DFS8888", "DFS7777"],
        },
        "messages": [{"role": "user", "content": "Payroll gross earnings 999999; net pay 888888"}],
        "records": [{"leave_balance": 99, "performance_rating": "Outstanding", "training_course": "Secret course"}],
        "outputs": {
            "answer": "Private HR answer with employee-specific details",
            "sources": [{
                "excerpt": "Restricted handbook excerpt and medical details",
                "text": "Raw handbook chunk text",
                "metadata": {
                    "policy_id": "DFS-LV-7.1",
                    "chapter_number": "07",
                    "section_number": "7.1",
                    "page_number": 22,
                    "printed_page_number": 22,
                    "access_tier": "ALL",
                    "employee_name": "Synthetic Person Name",
                },
            }],
        },
        "credentials": {"api_key": "fake-test-credential-only", "authorization": "Bearer fake-test-token-only"},
    }


def test_nested_run_create_payloads_keep_only_safe_operational_and_reference_data():
    raw = _sensitive_payload()
    run_ids = [str(uuid4()) for _ in range(3)]
    nested = [
        {"id": run_ids[0], "trace_id": run_ids[0], "name": "LangGraph", "run_type": "chain",
         "inputs": raw, "outputs": raw["outputs"], "extra": {"metadata": {
             "role_category": "EMPLOYEE", "access_scope_category": "employee_self",
             "api_key": "fake-test-credential-only", "employee_id": "DFS9999",
             "status": "success", "duration_ms": 37,
         }, "runtime": {"secret": "fake-test-token-only"}},
         "serialized": {"prompt": "raw HR prompt", "api_key": "fake-test-credential-only"},
         "events": [{"output": "payslip amount 999999"}],
         "tags": ["deccan-hr-assistant", "DFS9999"]},
        {"id": run_ids[1], "trace_id": run_ids[0], "parent_run_id": run_ids[0],
         "name": "policy_researcher", "run_type": "chain", "inputs": raw,
         "outputs": raw["outputs"], "extra": {"metadata": {"langgraph_node": "policy_researcher"}}},
        {"id": run_ids[2], "trace_id": run_ids[0], "parent_run_id": run_ids[1],
         "name": "handbook_search", "run_type": "tool", "inputs": raw,
         "outputs": raw["outputs"], "error": "private exception with HR values and token fake-test-token-only"},
    ]

    captured = [sanitize_run_payload(run) for run in nested]
    serialized = json.dumps(captured, sort_keys=True)

    for forbidden in (
        "DFS9999", "DFS8888", "DFS7777", "user-secret-991", "private.username",
        "Synthetic Person Name", "private.person@example.invalid", "+1-555-0100",
        "Show employee", "gross earnings 999999", "net pay 888888", "leave_balance",
        "Outstanding", "Secret course", "Restricted handbook excerpt", "Raw handbook chunk text",
        "Private HR answer", "raw HR prompt", "fake-test-credential-only", "fake-test-token-only",
        "employee_id", "employee_name", "serialized", "events", "runtime",
    ):
        assert forbidden not in serialized

    assert captured[0]["name"] == "LangGraph"
    assert captured[1]["name"] == "policy_researcher"
    assert captured[2]["name"] == "handbook_search"
    assert captured[0]["extra"]["metadata"] == {
        "role_category": "EMPLOYEE", "access_scope_category": "employee_self",
        "status": "success", "duration_ms": 37,
    }
    ref = captured[0]["outputs"]["sources"][0]["metadata"]
    assert ref == {
        "policy_id": "DFS-LV-7.1", "chapter_number": "07", "section_number": "7.1",
        "page_number": 22, "printed_page_number": 22, "access_tier": "ALL",
    }
    assert captured[2]["error"] == "operation_failed"


def test_run_updates_are_filtered_and_do_not_keep_raw_events_or_errors():
    safe = sanitize_update_payload(
        name="coordinator",
        end_time=datetime.now(timezone.utc),
        error="HR value 123456 and fake-test-credential-only",
        inputs=_sensitive_payload(),
        outputs=_sensitive_payload()["outputs"],
        extra={"metadata": {"role_category": "MANAGER", "access_scope_category": "manager_direct_reports",
                            "username": "private.username", "policy_id": "DFS-FAQ-29.3"}},
        tags=["langgraph", "DFS9999"],
        kwargs={"events": [{"message": "private"}], "trace_id": str(uuid4()),
                "authorization": "fake-test-token-only", "dotted_order": "unsafe-person-name"},
    )
    serialized = json.dumps(safe, sort_keys=True, default=str)
    for forbidden in ("DFS9999", "private.username", "private.person@example.invalid", "fake-test-credential-only",
                      "fake-test-token-only", "HR value 123456", "private\"", "authorization"):
        assert forbidden not in serialized
    assert safe["name"] == "coordinator"
    assert safe["error"] == "operation_failed"
    assert safe["tags"] == ["langgraph"]
    assert safe["extra"] == {"metadata": {
        "role_category": "MANAGER", "access_scope_category": "manager_direct_reports",
        "policy_id": "DFS-FAQ-29.3",
    }}


def test_installed_client_create_and_update_hooks_sanitize_before_sdk_serialization(monkeypatch):
    client = object.__new__(PrivacySafeLangSmithClient)
    client._hide_inputs = sanitize_trace_payload
    client._hide_outputs = sanitize_trace_payload
    client._anonymizer = None
    client._privacy_project_name = "local-test-project"
    run = {
        "name": "coordinator", "run_type": "chain", "inputs": _sensitive_payload(),
        "outputs": _sensitive_payload()["outputs"],
        "extra": {"metadata": {"employee_id": "DFS9999", "status": "success"},
                  "runtime": {"authorization": "fake-test-token-only"}},
        "serialized": {"api_key": "fake-test-credential-only"},
        "events": [{"value": "secret"}],
    }
    created = client._run_transform(run)
    create_json = json.dumps(created, default=str)
    assert "coordinator" in create_json and "status" in create_json
    for forbidden in ("DFS9999", "employee_id", "fake-test-token-only", "fake-test-credential-only", "serialized", "events"):
        assert forbidden not in create_json

    create_call = {}
    monkeypatch.setattr(Client, "create_run", lambda _self, name, inputs, run_type, **kwargs:
                        create_call.update(name=name, inputs=inputs, run_type=run_type, **kwargs))
    client.create_run("coordinator", _sensitive_payload(), "chain", project_name="local-test-project",
                      revision_id="fake-test-credential-only", extra={"metadata": {"employee_id": "DFS9999"}},
                      serialized={"prompt": "sensitive"}, events=[{"private": "content"}])
    create_call_json = json.dumps(create_call, default=str)
    for forbidden in ("DFS9999", "employee_id", "fake-test-credential-only", "sensitive", "serialized", "events"):
        assert forbidden not in create_call_json

    updated = {}
    monkeypatch.setattr(Client, "update_run", lambda _self, run_id, **kwargs: updated.update(run_id=run_id, **kwargs))
    client.update_run(
        str(uuid4()), name="handbook_search", error="sensitive error DFS9999",
        inputs=_sensitive_payload(), outputs=_sensitive_payload()["outputs"],
        extra={"metadata": {"employee_id": "DFS9999", "policy_id": "DFS-LV-7.1"}},
        events=[{"message": "confidential"}], attachments={"private": b"data"},
        api_key="fake-test-credential-only",
    )
    update_json = json.dumps(updated, default=str)
    assert "handbook_search" in update_json and "DFS-LV-7.1" in update_json
    for forbidden in ("DFS9999", "employee_id", "fake-test-credential-only", "sensitive error", "confidential", "fake-test-token-only"):
        assert forbidden not in update_json
    assert updated["attachments"] is None


def test_sanitizer_is_fail_closed_for_unknown_and_sensitive_metadata():
    safe = sanitize_trace_payload({
        "employee_ids": ["DFS1001", "DFS1002"],
        "username": "someone",
        "query": "personal employee question",
        "metadata": {"access_tier": "ALL", "chapter_number": "07", "pdf_page": 22,
                      "api_key": "fake-test-credential-only", "direct_reports": ["DFS1001"]},
    })
    assert safe == {"metadata": {"access_tier": "ALL", "chapter_number": "07", "pdf_page": 22}}


def test_trace_invocation_adds_only_role_and_scope_categories(monkeypatch):
    import langchain_core.tracers.context as tracing_context
    import hr_assistant.tracing_privacy as privacy

    observed = {}

    class FakeClient:
        def __init__(self, *, api_key, project_name):
            observed["client_key_received"] = bool(api_key)
            observed["project"] = project_name

    @contextmanager
    def fake_tracing(*, project_name, client):
        observed["context_client"] = client
        yield object()

    class Graph:
        def invoke(self, state, config=None):
            observed["state"] = state
            observed["config"] = config
            return {"answer": "synthetic result"}

    monkeypatch.setattr(privacy, "PrivacySafeLangSmithClient", FakeClient)
    monkeypatch.setattr(tracing_context, "tracing_v2_enabled", fake_tracing)
    identity = SimpleNamespace(role="HR_ADMIN", user_id="private-user", employee_id="DFS9001",
                               username="private.username", direct_report_ids=frozenset({"DFS8001"}))
    state = {"question": "synthetic HR question", "identity": identity}
    result = invoke_with_privacy_tracing(Graph(), state, identity, enabled=True,
                                         api_key="fake-test-credential-only", project_name="local-test")
    assert result == {"answer": "synthetic result"}
    assert observed["state"] is state
    assert observed["config"] == {"metadata": {
        "role_category": "HR_ADMIN", "access_scope_category": "hr_admin_authorized",
    }}
    assert "employee_id" not in json.dumps(observed["config"])
    assert "username" not in json.dumps(observed["config"])


def test_disabled_tracing_does_not_construct_client_or_change_graph_state():
    identity = SimpleNamespace(role="EMPLOYEE", employee_id="DFS9001")

    class Graph:
        def invoke(self, state, config=None):
            assert config is None
            return state

    state = {"question": "synthetic only", "identity": identity}
    assert invoke_with_privacy_tracing(Graph(), state, identity, enabled=False,
                                       api_key="", project_name="local-test") is state
