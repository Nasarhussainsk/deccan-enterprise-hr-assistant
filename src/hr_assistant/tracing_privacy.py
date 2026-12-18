"""Fail-closed LangSmith payload filtering for the HR assistant.

LangSmith 0.2.x anonymizes run inputs and outputs, but metadata, serialized
objects, errors, events and attachments have separate paths. This client
filters at the shared client boundary used by root and nested callbacks.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from langsmith import Client


_SAFE_RUN_NAMES = frozenset({
    "classifier", "policy_researcher", "data_analyst", "coordinator",
    "response_validator", "handbook_search", "policy_id_lookup",
    "own_profile", "employee_profile", "leave_balance", "latest_payslip",
    "leave_application_history", "manager_pending_leave", "manager_training_status",
    "hr_admin_training_records", "hr_admin_performance_ratings",
    "manager_direct_report_directory", "expense_claim_status", "employee_directory",
    "ChatOpenAI", "RunnableSequence", "RunnableLambda", "RunnableParallel",
    "LangGraph", "StateGraph", "ChatPromptTemplate",
})
_SAFE_RUN_TYPES = frozenset({"chain", "tool", "llm", "retriever", "prompt", "parser", "embedding"})
_ROLES = frozenset({"EMPLOYEE", "MANAGER", "HR_ADMIN", "PAYROLL_ADMIN"})
_SCOPES = frozenset({"employee_self", "manager_direct_reports", "hr_admin_authorized", "payroll_admin_self"})
_TIERS = frozenset({"ALL", "MGR", "HR"})
_STATUSES = frozenset({"success", "ok", "error", "failed", "blocked", "refused", "denied"})
_OPERATIONS = frozenset({
    "handbook_search", "policy_id_lookup", "own_profile", "employee_profile",
    "leave_balance", "latest_payslip", "leave_application_history",
    "manager_pending_leave", "manager_training_status", "hr_admin_training_records",
    "hr_admin_performance_ratings", "manager_direct_report_directory",
    "expense_claim_status", "employee_directory",
})
_STRUCTURAL_KEYS = frozenset({"metadata", "sources", "references", "results", "items", "output", "result", "documents"})
_POLICY_ID = re.compile(r"DFS-[A-Z]{2,8}-[A-Z0-9]*\d[A-Z0-9]*(?:\.\d+)*\Z")
_SECTION = re.compile(r"(?:[A-Z]\.)?\d+(?:\.\d+)*\Z")
_DOTTED_ORDER = re.compile(r"[0-9T:.+Z/#a-fA-F\-]+\Z")


def _safe_scalar(key: str, value: Any) -> Any:
    """Return a strictly validated operational value, or None to drop it."""
    key = key.lower()
    if key == "policy_id":
        return value if isinstance(value, str) and _POLICY_ID.fullmatch(value) else None
    if key == "role_category":
        return value if isinstance(value, str) and value in _ROLES else None
    if key == "access_scope_category":
        return value if isinstance(value, str) and value in _SCOPES else None
    if key in {"access_tier", "tier"}:
        return value if isinstance(value, str) and value in _TIERS else None
    if key in {"chapter_number", "chapter_no"}:
        return value if isinstance(value, str) and re.fullmatch(r"\d{1,3}", value) else None
    if key in {"section_number", "section_no"}:
        return value if isinstance(value, str) and _SECTION.fullmatch(value) else None
    if key in {"page_number", "pdf_page", "printed_page_number", "result_count", "count", "duration_ms", "langgraph_step"}:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return None
        return value if value <= 1_000_000 else None
    if key == "status":
        return value if isinstance(value, str) and value.lower() in _STATUSES else None
    if key in {"operation_category", "tool_name"}:
        return value if isinstance(value, str) and value in _OPERATIONS else None
    if key in {"node_name", "langgraph_node"}:
        return value if isinstance(value, str) and value in _SAFE_RUN_NAMES else None
    if key in {"document_version", "version"}:
        return value if isinstance(value, str) and re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){0,2}", value) else None
    if key == "document_title":
        return value if value == "Deccan Financial Services Employee Handbook" else None
    return None


def sanitize_trace_payload(value: Any) -> Any:
    """Keep only validated policy references and bounded operational metadata."""
    if isinstance(value, dict):
        safe: dict[str, Any] = {}
        for raw_key, child in value.items():
            if not isinstance(raw_key, str):
                continue
            key = raw_key.lower()
            scalar = _safe_scalar(key, child)
            if scalar is not None:
                safe[key] = scalar
            elif key in _STRUCTURAL_KEYS:
                cleaned = sanitize_trace_payload(child)
                if cleaned not in ({}, [], None):
                    safe[key] = cleaned
        return safe
    if isinstance(value, (list, tuple)):
        return [item for item in (sanitize_trace_payload(entry) for entry in value) if item not in ({}, [], None)]
    return None


def safe_trace_metadata(identity: Any) -> dict[str, str]:
    role = getattr(identity, "role", None)
    scope_by_role = {
        "EMPLOYEE": "employee_self",
        "MANAGER": "manager_direct_reports",
        "HR_ADMIN": "hr_admin_authorized",
        "PAYROLL_ADMIN": "payroll_admin_self",
    }
    scope = scope_by_role.get(role)
    if role not in _ROLES or scope is None:
        return {}
    return {"role_category": role, "access_scope_category": scope}


def _safe_run_name(name: Any, run_type: Any) -> str:
    if isinstance(name, str) and name in _SAFE_RUN_NAMES:
        return name
    return run_type if isinstance(run_type, str) and run_type in _SAFE_RUN_TYPES else "chain"


def _safe_uuid(value: Any) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _safe_extra(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    metadata = sanitize_trace_payload(value.get("metadata", {}))
    return {"metadata": metadata} if metadata else {}


def sanitize_run_payload(run: Any, *, project_name: str | None = None) -> dict[str, Any]:
    """Fail-closed projection for create payloads before SDK serialization."""
    if hasattr(run, "dict") and callable(run.dict):
        run = run.dict()
    if not isinstance(run, dict):
        return {}
    run_type = run.get("run_type") if run.get("run_type") in _SAFE_RUN_TYPES else "chain"
    safe: dict[str, Any] = {"run_type": run_type, "name": _safe_run_name(run.get("name"), run_type)}
    for key in ("id", "trace_id", "parent_run_id", "session_id"):
        value = _safe_uuid(run.get(key))
        if value is not None:
            safe[key] = value
    for key in ("start_time", "end_time"):
        value = run.get(key)
        if isinstance(value, datetime):
            safe[key] = value
        elif isinstance(value, str) and len(value) <= 40 and re.fullmatch(r"[0-9T:.+Z-]+", value):
            safe[key] = value
    dotted_order = run.get("dotted_order")
    if isinstance(dotted_order, str) and len(dotted_order) <= 512 and _DOTTED_ORDER.fullmatch(dotted_order):
        safe["dotted_order"] = dotted_order
    session_name = run.get("session_name")
    if isinstance(session_name, str) and project_name and session_name == project_name:
        safe["session_name"] = session_name
    for key in ("inputs", "outputs"):
        if key in run:
            safe[key] = sanitize_trace_payload(run[key])
    safe["extra"] = _safe_extra(run.get("extra"))
    tags = run.get("tags")
    if isinstance(tags, list):
        safe_tags = [tag for tag in tags if isinstance(tag, str) and tag in {"deccan-hr-assistant", "langgraph"}]
        if safe_tags:
            safe["tags"] = safe_tags
    if run.get("error"):
        safe["error"] = "operation_failed"
    return safe


def sanitize_update_payload(*, name: str | None, end_time: datetime | None, error: Any,
                            inputs: Any, outputs: Any, extra: Any, tags: Any,
                            kwargs: dict[str, Any]) -> dict[str, Any]:
    """Sanitize the SDK PATCH path, including events and arbitrary kwargs."""
    safe: dict[str, Any] = {
        "name": _safe_run_name(name, "chain") if name is not None else None,
        "end_time": end_time if isinstance(end_time, datetime) else None,
        "error": "operation_failed" if error else None,
        "inputs": sanitize_trace_payload(inputs) if inputs is not None else None,
        "outputs": sanitize_trace_payload(outputs) if outputs is not None else None,
        "events": None,
        "extra": _safe_extra(extra),
        "attachments": None,
        "tags": [tag for tag in (tags or []) if isinstance(tag, str) and tag in {"deccan-hr-assistant", "langgraph"}],
    }
    for key in ("trace_id", "parent_run_id", "session_id"):
        value = _safe_uuid(kwargs.get(key))
        if value is not None:
            safe[key] = value
    dotted_order = kwargs.get("dotted_order")
    if isinstance(dotted_order, str) and len(dotted_order) <= 512 and _DOTTED_ORDER.fullmatch(dotted_order):
        safe["dotted_order"] = dotted_order
    return safe


class PrivacySafeLangSmithClient(Client):
    """LangSmith client that sanitizes every root and nested run before upload."""

    def __init__(self, *, api_key: str, project_name: str):
        super().__init__(
            api_key=api_key,
            hide_inputs=sanitize_trace_payload,
            hide_outputs=sanitize_trace_payload,
        )
        safe_project = project_name if (
            isinstance(project_name, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,79}", project_name)
            and (not api_key or api_key not in project_name)
        ) else "deccan-hr-assistant-langgraph"
        self._privacy_project_name = safe_project

    def create_run(self, name: str, inputs: dict[str, Any], run_type: str, *,
                   project_name: str | None = None, revision_id: Any = None, **kwargs: Any) -> None:
        # Sanitize before any LangSmith Client logic (sampling, transformation,
        # batching or serialization) receives the payload.
        safe = sanitize_run_payload({**kwargs, "name": name, "inputs": inputs, "run_type": run_type})
        forwarded = {key: value for key, value in safe.items() if key not in {"name", "inputs", "run_type"}}
        selected_project = project_name if project_name == self._privacy_project_name else self._privacy_project_name
        return super().create_run(
            safe.get("name", "chain"), safe.get("inputs", {}), safe.get("run_type", "chain"),
            project_name=selected_project, revision_id=None, **forwarded,
        )

    @staticmethod
    def _insert_runtime_env(runs: list[dict[str, Any]]) -> None:
        # SDK runtime metadata can include arbitrary environment values. Keep
        # only explicit metadata that already passed through our allowlist.
        for run in runs:
            run["extra"] = _safe_extra(run.get("extra"))

    def _run_transform(self, run: Any, update: bool = False, copy: bool = False) -> dict:
        return super()._run_transform(sanitize_run_payload(run, project_name=self._privacy_project_name), update=update, copy=copy)

    def update_run(
        self,
        run_id: Any,
        *,
        name: str | None = None,
        end_time: datetime | None = None,
        error: str | None = None,
        inputs: dict | None = None,
        outputs: dict | None = None,
        events: Any = None,
        extra: dict | None = None,
        tags: list[str] | None = None,
        attachments: Any = None,
        **kwargs: Any,
    ) -> None:
        safe_run_id = _safe_uuid(run_id)
        if safe_run_id is None:
            # Drop malformed identifiers rather than allowing arbitrary text
            # to enter the trace update path.
            return
        safe = sanitize_update_payload(name=name, end_time=end_time, error=error,
                                       inputs=inputs, outputs=outputs, extra=extra,
                                       tags=tags, kwargs=kwargs)
        super().update_run(
            safe_run_id,
            name=safe.pop("name"), end_time=safe.pop("end_time"), error=safe.pop("error"),
            inputs=safe.pop("inputs"), outputs=safe.pop("outputs"), events=safe.pop("events"),
            extra=safe.pop("extra"), tags=safe.pop("tags"), attachments=safe.pop("attachments"),
            **safe,
        )


def invoke_with_privacy_tracing(graph: Any, state: dict, identity: Any, *, enabled: bool, api_key: str, project_name: str) -> Any:
    """Invoke normally, or trace through the privacy-filtered client only."""
    if not enabled or not api_key:
        return graph.invoke(state)
    from langchain_core.tracers.context import tracing_v2_enabled

    client = PrivacySafeLangSmithClient(api_key=api_key, project_name=project_name)
    with tracing_v2_enabled(project_name=project_name, client=client):
        return graph.invoke(state, config={"metadata": safe_trace_metadata(identity)})
