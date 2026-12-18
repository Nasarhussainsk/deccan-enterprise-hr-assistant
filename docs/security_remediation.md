# Security remediation: payroll and target scoping

This document records targeted remediation of three findings from the four-role acceptance audit. Permissions continue to come from the shipped SQLite `access_rules` table. No database rows, access rules, handbook files, Chroma collections, Docker configuration, or deployment settings were changed.

## Corrections

1. **PAYROLL_ADMIN payslips:** the database role rule remains `payroll=all`, but that does not establish an assignment to any employee. No payroll assignment table exists. The repository now rejects a PAYROLL_ADMIN target other than the authenticated employee before a payroll query. LangChain tools and the API graph use this repository/preflight behavior. MCP has no target parameter and continues to resolve its principal from backend process context.
2. **Manager graph targets:** server-resolved Manager identity contains direct-report IDs and exact names loaded from `employees.manager_id`. The classifier checks explicit IDs/names and data category before tools are created. Unknown names, non-report IDs, and unsupported categories are denied. The repository still checks authorization before its protected query. Named direct-report leave requests are resolved to one employee ID, avoiding team over-fetch.
3. **MCP own leave:** `own_leave_balance` passes the authenticated principal's employee ID explicitly, so Manager scope cannot widen this own-record tool to direct reports.

## Verification

Focused security command (audit writes disabled in-process and pytest cache disabled):

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/security/test_role_security_fixes.py','tests/security/test_authorization.py','tests/security/test_graph_workflow_security.py','tests/security/test_mcp_security.py']))"
```

Result: **33 passed, 1 warning**. Tests include real MCP stdio subprocess discovery and calls for EMPLOYEE, MANAGER, HR_ADMIN, and PAYROLL_ADMIN; direct repository and LangChain tool payroll denial; API denial; Manager out-of-scope ID and unknown-name denial with zero graph-time DB connections, tool construction, and model calls; and permitted targeted Manager direct-report leave access.

Full suite with live RAG retrieval enabled:

```powershell
$env:RUN_LIVE_RAG_TESTS='1'; $env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider']))"
```

Result: **50 passed, 6 dependency warnings**. The live RAG test queried the existing persistent collection; it did not ingest or mutate collections.

Live model-backed workflow checks were run with audit writes disabled. **6/6 passed:** Employee policy, Employee own leave, Manager direct-report leave, PAYROLL_ADMIN own payslip, PAYROLL_ADMIN cross-employee denial, and mixed policy/database. Only source counts, record counts, citation presence, and pass/fail were emitted; no record values or answer text were printed.

## Limitations

- PAYROLL_ADMIN cross-employee payroll is denied until a trusted assignment source is designed and populated under separate authorization approval.
- The four-role MCP checks cover the two exposed own-record tools. MCP has no direct-report team operation.
- There is no POSH, medical, or EAP table in the current database, nor a case-owner field/source. Sensitive case-owner behavior therefore remains unverified; this remediation adds no such data path.
- The full suite reports existing dependency deprecation warnings. Docker, frontend, and cloud deployment behavior were outside this remediation.

## Role-aware pages and workflow routing

- Dashboard navigation is updated only through Streamlit button callbacks, which run before the keyed sidebar radio is recreated. Handbook, My Leave, and My Payslip now open dedicated pages instead of routing their data requests through chat.
- FastAPI personal leave and payslip routes resolve identity from the demo token or validated bearer token and always pass that server-resolved employee ID to the repository. No request parameter can select another employee.
- Handbook chapter/policy catalog results are filtered by SQLite-derived authorized tiers. Handbook text search and exact policy requests reuse the current tier-filtered Chroma retriever; responses contain only authorized metadata and content.
- Manager team leave queries return direct reports only using `employees.manager_id`; Manager own leave continues to use an explicit authenticated target. Manager training and pending-leave queries check both the applicable operation rule and employee relationship rule.
- HR Admin target-profile requests use the existing `employees=all` rule and a fixed projection; the requested ID is a parameterized SQL value. Other roles cannot use the tool to bypass their scope.
- Regression tests for these behaviors are in `tests/security/test_frontend_navigation.py`, `tests/security/test_api_read_pages.py`, and the graph/role-security test modules. Actual command results are recorded in `BUILD_PROGRESS.md`.

The Employee access rule does not authorize grade or employment status on the personal profile. HR Admin training and performance reads were subsequently implemented with dedicated fixed-projection repository/tools under existing rules; see the dated HR Admin section in `BUILD_PROGRESS.md`. Employee training/performance, Manager performance, and department headcount remain unavailable. The headcount view has no access rule. No permissions or records were added for the HR Admin implementation.

## End-to-end audit follow-up

- The current offline suite and four-role regression checks passed; exact dated commands and outcomes are recorded in `BUILD_PROGRESS.md`.
- The reported NumPy 1.26.4/PyArrow incompatibility was later confirmed in the Docker frontend: Python 3.11 selected PyArrow 26.0.1 while NumPy remained 1.26.4. The project now pins NumPy 1.26.4 with PyArrow 25.0.1 and checks NumPy-to-PyArrow table conversion during Docker build. The image has not been rebuilt; runtime validation is pending.
- The API process started on loopback, but host HTTP requests timed out in this execution environment. API TestClient checks passed; they do not establish external/local-socket reachability.
- No live model-backed workflow ran because `api.openai.com` did not resolve. No database records, access rules, Chroma collections, or active collection pointer were changed during this audit.

## Confirmed Docker NumPy/PyArrow issue

`uv.lock` had a Python marker selecting PyArrow 25.0.1 below Python 3.11 and 26.0.1 on Python 3.11+, while NumPy remained 1.26.4. PyArrow 26 requires NumPy 2.0+, causing Streamlit's NumPy-backed dataframe conversion to fail. The project now directly pins NumPy 1.26.4 and PyArrow 25.0.1, with one PyArrow version across supported Python versions. Dockerfile installs with `uv sync --frozen --no-dev`; its smoke check converts a NumPy array into a PyArrow table. No container was rebuilt, stopped, or restarted for this fix.

Validation: `uv lock --check` passed (174 packages); `uv pip check --python .venv\Scripts\python.exe` passed (151 installed packages); the focused conversion regression passed; the full frontend navigation module passed (11 tests). The local interpreter is Python 3.10. Docker runtime validation on Python 3.11 remains pending review and a later rebuild.

## Employee chat self-reference resolution

FastAPI resolves the authenticated demo token or validated bearer subject to a trusted `Identity`, then passes that same object to `build_graph` and the graph state. Standalone profile/leave/payslip routes also derive the employee ID from this identity. The chat bug was in graph preflight/resolution: foreign-looking prompt IDs were denied even alongside “my …”, and Employee self-resolution did not explicitly return the authenticated ID (Manager self-resolution already did).

The workflow now uses `identity.employee_id` for Employee self-references, disregarding any conflicting ID in that self-referential prompt. Foreign IDs without self-reference remain denied before tool construction, business repository reads, and model invocation. Authorized repository/tool checks remain in place; no access rules changed.

Regression coverage is in `tests/security/test_employee_self_reference.py`. Focused API-to-graph tests plus graph security tests: **25 passed, 1 warning**. Full offline suite: **99 passed, 1 skipped, 6 warnings**; live RAG remains gated and was not executed. Audit writes were disabled in-process. No Docker operation was performed.
