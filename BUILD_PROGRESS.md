# Build progress

## Phase 1 - Source inspection

- Copied supplied handbook, SQLite database, schema, database README, and validator to project-owned locations; originals remain untouched.
- Inspected actual SQLite schema objects, access rules, roles, demo mappings, constraints, views, and data counts.
- Ran supplied validation: 38 checks passed, 0 failed.
- Extracted all 88 PDF pages, created complete page text and a page contact sheet, visually reviewed the contact sheet, and compared metadata policy IDs. Database has 203 section IDs; the corrected parser recognizes appendix identifiers and parser tests match all 203 metadata records.
- Source ZIP is absent from the supplied folder.

## Phase 2 - Foundation (partial)

- Added pinned direct dependencies and `uv.lock`, settings, structured logging, `.env.example`, `.gitignore`, `.dockerignore`, Dockerfile, and Compose.
- Added FastAPI and Streamlit interfaces. Chroma's native extension requires MSVC on local Windows; the container installs Linux build tools.

## Phase 3 - Security/database (partial)

- Added server-resolved demo identity, access_rules authorization, read-only SQLite business queries, parameterized repository, direct-report verification, safe directory projection, and separate controlled audit writes.
- Implemented profile, leave balance/history, payslip, direct-report pending leave/training, and authorized expense status paths.
- Added OIDC/JWT validation with JWKS signature, issuer/audience/expiry checks, and subject-to-database mapping. Live identity provider configuration, full row/column coverage for every table, rate limiting, and complete security matrix remain.

## Phase 4 - RAG (partial)

- Added page-aware PyMuPDF parser, policy ID segmentation, source metadata matching, tier-homogeneous chunk creation, printed/PDF page separation, Chroma/OpenAI embedding integration, exact policy lookup, and tier-filtered semantic retrieval with threshold.
- Parser tests validate all 203 policies and ALL/MGR/HR tiers. The handbook was staged with the configured OpenAI embedding model, validated, and promoted through the retained-collection pointer workflow described in `docs/rag_rebuild.md`.

## Phase 5 - Tools and MCP (partial)

- Added ten LangChain tools, read-only MCP stdio server/client, trusted `Identity` propagation from backend configuration, and permission reuse through repository methods.
- Executed MCP tool discovery and authorized leave-balance call successfully. Production identity transport and parity tests remain.

## Phase 6 - LangGraph (partial)

- Added typed state, classifier, policy researcher, data analyst, coordinator, deterministic citation/source validator, and conditional routing. No model-backed run was possible without an API key and indexed Chroma store.

## Phase 7 - API/frontend (partial)

- Added health, database-backed demo persona list/login, current-user, own profile, chat, and ingestion-status endpoints. Frontend displays demo warning and mapped role.
- Demo auth is not production auth. OIDC/JWT validation, full admin/report routes, CORS/request IDs, and rate limiting remain.

## Phase 8 - Evaluation/deployment (partial)

- Added architecture and run docs, Dockerfile, local-only Compose, Linux native build prerequisite, and environment template. Docker image execution remains unverified where the Docker Desktop engine is inaccessible. Cloud deployment is outside this portfolio project's scope; SQLite and Chroma remain local single-replica stores.

## Commands and results

- `python scripts/validate_db.py data/database/deccan_hr.sqlite` — PASS, 38/38.
- `pdfinfo data/source/handbook.pdf` — PASS, 88-page metadata read.
- `pytest -q` — PASS, 18 tests.
- Python syntax compilation — PASS, 22 source modules.
- MCP client test — PASS, tool discovery and leave-balance call.
- `uv lock` — PASS, 170 packages resolved.
- `uv pip install -e .` initially failed on Windows because `chroma-hnswlib` needs MSVC. OpenAI embeddings, Chroma ingestion/search, and local API/frontend smoke checks are now verified below; Docker build and Compose remain unverified.
- `python scripts/rebuild_handbook.py stage` — PASS, 386 chunks, all 203 policy IDs, SQLite tier checks, PDF page 22 metadata checks, and Employee annual-leave retrieval.
- `python scripts/rebuild_handbook.py promote deccan_handbook_stage_448d06e05cf24094` — PASS; active collection pointer switched after retaining and verifying the prior active collection as `deccan_handbook_backup_20261216T053030Z_8171ad` (386 chunks).
- `.venv/Scripts/python.exe -m pytest -q` with `RUN_LIVE_RAG_TESTS=1` — PASS, 25 tests, 6 warnings.
- Local API/Streamlit smoke — PASS on loopback ports 18000/18501: API health, frontend health, and model-backed `/chat` returned the expected Employee-authorized leave references.

## Remaining acceptance work

- Docker image/Compose execution and persistent-storage restart validation remain unverified.
- Rebuild rollback is covered by temporary-Chroma tests; no manual rollback of the successfully promoted handbook was performed.
- Configure/test a live OIDC provider and production MCP principal propagation.
- Broad API/frontend parity and every-operation row/column verification remain incomplete; the four-role checks recorded below are targeted security checks, not full acceptance.
- Implement/verify HR-authorized search and case-owner safeguards when an authorized case ownership source exists.
- Validate citations, calculation provenance, Docker Compose, and production startup.

## Latest targeted security remediation (2026-12-16)

- Fixed PAYROLL_ADMIN cross-employee payslip access: the role's actual `payroll=all` rule is not treated as an employee assignment. The repository rejects foreign employee IDs before querying payroll. No assignment table exists in the current schema.
- Fixed Manager graph target ordering: server-resolved Manager identities carry direct-report IDs/names from `employees.manager_id`; out-of-scope IDs/names and unsupported target categories are denied before tools are constructed. Supported single-report leave queries resolve to one employee and remain repository-authorized.
- Fixed MCP `own_leave_balance` to pass the authenticated principal's own employee ID explicitly, preventing Manager direct-report rows from appearing in this own-record tool.
- Added focused regression tests in `tests/security/test_role_security_fixes.py`, including actual stdio MCP calls for all four roles, repository/tool/API payroll checks, zero DB/tool/model calls for unauthorized Manager targets, and legitimate direct-report access.
- Focused security tests — PASS, 33 tests, 1 warning. Full suite with `RUN_LIVE_RAG_TESTS=1` — PASS, 50 tests, 6 dependency warnings. Exact commands and results are in `docs/security_remediation.md`.
- Live model-backed workflows — PASS, 6/6: Employee policy, Employee own leave, Manager direct-report leave, PAYROLL_ADMIN own payslip, PAYROLL_ADMIN foreign-target denial, and mixed handbook/database. Audit persistence was disabled during verification; output contained no record values.
- Existing Chroma collection was queried read-only; no ingestion or collection/active-pointer changes were performed.
- Remaining sensitive-data limitation: the SQLite schema contains no POSH, medical, or EAP tables and has no case-owner source. Those controls remain unverified. Docker and broader frontend/API parity also remain unverified.

## Frontend upgrade (2026-12-16)

- Replaced the minimal Streamlit page with a navy/teal enterprise workspace: responsive CSS, branded sidebar, API-backed demo sign-in, personalized role dashboard, profile view, AI chat history, loading/errors/session-expiry handling, expandable handbook/database citations, and role-specific shortcuts.
- Frontend business data uses only existing FastAPI endpoints; no SQLite/repository import, new backend endpoint, permission, dependency, or deployment setting was added. Dashboard cards are navigation actions, not fabricated metrics. Payroll Admin sees only own-payslip shortcuts.
- Added `tests/security/test_frontend_navigation.py`. `python -m pytest tests/security/test_frontend_navigation.py -q -p no:cacheprovider` — PASS, 5 tests: all four role menus and structured citation rendering.
- FastAPI `TestClient` demo persona check — PASS, login resolved all four roles from `/auth/demo/personas`; no record values were emitted.
- Full offline suite: `RUN_LIVE_RAG_TESTS=''`, audit writes disabled in-process, `python -m pytest -q -p no:cacheprovider` — PASS, 54 passed, 1 skipped, 6 dependency warnings.
- `RUN_LIVE_RAG_TESTS=1` suite attempt — 53 passed, 1 failed at the live retrieval test because the environment could not resolve `openaipublic.blob.core.windows.net` for the tokenizer asset. The Chroma collection was not modified.
- `python -m py_compile src/hr_assistant/frontend.py` — PASS. `docker compose config --quiet` — PASS; `docker compose config --services` returned only `api` and `frontend`.
- `docker compose up --build -d` — BLOCKED, Docker Desktop engine access returned permission denied on `npipe:////./pipe/dockerDesktopLinuxEngine`. Local Uvicorn/Streamlit processes started on ports 18000/18501, but API/browser requests to loopback timed out from this environment; processes were stopped. Therefore UI-to-live-API, real chat/citation rendering, and desktop/mobile visual sizing remain unverified. AppTest covers UI state/navigation and synthetic citation rendering only.

## Consolidated role workflow remediation (2026-12-16)

### Completed

- Dashboard Quick Access and directory search navigation now use Streamlit button callbacks. The destination is set before the sidebar radio is recreated, removing the `selected_page` post-widget mutation. The AI Assistant, Handbook, Leave, Payslip, Team Reports, and Directory pages route to their distinct destinations.
- Added read-only FastAPI routes for authenticated own leave balances/history, own latest payslip, authorized handbook catalog, and authorized semantic/exact-policy retrieval. Personal routes always pass the server-resolved employee ID; query-string target IDs are ignored. Catalog results filter chapter and section metadata by the authenticated role's SQLite-derived handbook tiers.
- HR Admin target-profile questions now invoke a parameterized `employee_profile` LangChain tool using the existing `employees=all` rule and a fixed projection. No access rule was changed. The tested target profiles were present in the database.
- Manager untargeted team leave queries now return actual direct reports only (no own row), using `employees.manager_id`; approved employee name columns are included in this report. Manager own leave uses the existing trusted self-target path. Manager training and pending leave queries check both the operation rule and employee relationship rule.
- Policy wording is classified to handbook retrieval when no data subject is named. Performance, rating, training, and headcount requests now route to their explicit unsupported/denied response instead of accidentally querying the handbook. Unsupported operations return before tool construction or database/vector/model retrieval.
- Payslip pages do not add a currency symbol. The payroll table has no currency column; assistant instructions also forbid adding a currency code/symbol absent from an authorized source.
- Updated local-only README, frontend navigation/security documentation, and testing instructions. No cloud configuration, Compose file, authorization rule, SQLite record, or Chroma collection was changed; no handbook ingestion was run.

### Unsupported or unresolved

- Employee grade and employment status are not in the Employee profile allowlist and remain hidden.
- Employee training/performance reads and Manager performance reads remain unavailable; HR Admin reads are implemented below under existing access rules.

## HR Admin training and performance reads (2026-12-17)

- Added HR_ADMIN-only repository reads for `training_records` and `performance_ratings`, guarded by the authenticated `Identity` role and each table's existing SQLite `access_rules` scope `all`.
- Both reads use fixed minimal projections. They omit employee contact data, performance evaluator/score/increment/promotion details, and all payroll/compensation fields. No employee ID is accepted by either tool.
- Added no-argument LangChain tools and graph routing for training, performance, or combined requests. Server-created source metadata is checked against the current role, table rule, operation, reporting cycles, and exact result projection before coordinator model context is built. Manager training routing remains separate and unchanged.
- Workforce headcount remains unavailable because `v_headcount_by_department` has no access rule; no permission or database data was changed.
- Focused authorization and graph command: `$env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/security/test_hr_admin_read_workflows.py','tests/security/test_graph_workflow_security.py','tests/security/test_role_security_fixes.py','tests/security/test_authorization.py']))"` — **PASS, 63 passed, 1 dependency deprecation warning**.
- No live OpenAI workflow, Docker verification, or deployment verification was performed.
- Department headcount view has no `access_rules` row. Department-wide enumeration remains unavailable. HR Admin's existing directory operation remains name-based and returns only safe directory-view columns.
- POSH, medical/EAP and disciplinary case-owner checks remain unavailable where the schema lacks source tables or a verified owner mapping.
- Search citation correctness and model answer grounding were not live-validated in this run. OpenAI credentials were configured, but `api.openai.com` DNS resolution failed. The live retrieval test was skipped because `RUN_LIVE_RAG_TESTS` was unset/empty.
- Docker build and container smoke remain blocked by Docker Desktop engine permission denial. Compose configuration validation is separate and passed.

### Verification commands and actual results

- Focused regression suite (audit writes disabled in-process):

  ```powershell
  $env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/security/test_api_read_pages.py','tests/security/test_frontend_navigation.py','tests/security/test_role_security_fixes.py','tests/security/test_graph_workflow_security.py']))"
  ```

  **PASS — 59 passed, 1 warning, 58.64s.** Covers 16 Dashboard shortcuts across four roles, own API target binding, access-tier catalog, denial before Chroma for restricted exact policy, Manager own profile/leave, direct-report-only leave/history/training, HR Admin target profiles, unsupported categories, and existing graph/role security tests.

- Full offline test suite:

  ```powershell
  $env:RUN_LIVE_RAG_TESTS=''; $env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider']))"
  ```

  **PASS — 83 passed, 1 skipped, 6 warnings, 85.78s.** The skipped test is the explicitly gated live RAG retrieval test; OpenAI host resolution was unavailable.

- Database validator: `.venv\Scripts\python.exe scripts\validate_db.py data\database\deccan_hr.sqlite` — **PASS, 38 checks, 0 failed**.
- Python compilation: `.venv\Scripts\python.exe -m py_compile src/hr_assistant/main.py src/hr_assistant/frontend.py src/hr_assistant/agents/graph.py src/hr_assistant/agents/workflow_security.py src/hr_assistant/database/repository.py src/hr_assistant/tools.py` — **PASS**.
- Compose validation: `docker compose config --quiet` — **PASS**; `docker compose config --services` — **PASS**, exactly `api` and `frontend`; `docker compose config --format json` — **PASS**, published host IPs `127.0.0.1` for ports 8000 and 8501.
- Docker build: `docker compose build` — **BLOCKED**, `permission denied while trying to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`.
- Live RAG/model test — **NOT TESTED** because `api.openai.com` did not resolve. Credential presence was checked without printing or exposing the value.

## End-to-end audit follow-up (2026-12-16)

### Findings and changes

- The observed NumPy/PyArrow import/conversion error did not reproduce in the project's local Python 3.10 environment: NumPy 1.26.4 with PyArrow 25.0.1 converted a NumPy array successfully. The frontend test suite also rendered its synthetic table pages. `uv pip check` reports the installed dependency set is compatible.
- A reproducible setup weakness was found: Dockerfile used `pip install .` and did not copy/use `uv.lock`, so transitive dependencies could drift from local/tested versions. Dockerfile now installs pinned uv 0.13.9, performs `uv sync --frozen --no-dev` from the committed lock, and runs a NumPy/PyArrow conversion check during image build. The local README now uses `uv sync --frozen` rather than `python -m pip`, which is absent from the current venv, and avoids overwriting `.env` or re-ingesting an existing collection.
- Existing authorization, application/business logic, access rules, database data, Chroma collections, Compose ports, and MCP architecture were not changed in this audit follow-up.

### Current verification

- Focused suite (audit writes disabled): **60 passed, 1 warning, 41.27s**. This includes the new NumPy/PyArrow conversion regression, all four-role Quick Access navigation, API identity binding, role/tier checks, and graph security cases.
- Full offline suite: **84 passed, 1 skipped, 6 warnings, 58.77s**. The skipped test is the explicitly gated live Chroma/OpenAI retrieval test.
- Dependency checks: `uv lock --check` — **PASS, 175 locked packages resolved**; `uv pip check --python .venv\Scripts\python.exe` — **PASS, 151 installed packages compatible**.
- Database validator — **PASS, 38/38**. Python compilation — **PASS**. Compose config — **PASS**; only `api`/`frontend`, ports published on `127.0.0.1:8000` and `127.0.0.1:8501`.
- `docker compose build` was attempted twice. It first needed permission for the local Buildx lock; after granting the requested local config access, the retry was blocked by `permission denied while trying to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`. Therefore, the changed Dockerfile and its in-image conversion check have **not** been executed. Containers, health checks, and persistent-volume restart behavior remain unverified.
- A local Uvicorn process reported successful startup on `127.0.0.1:18000`, but host HTTP requests to `/health` and `/auth/demo/personas` timed out in this environment. The process was stopped. API TestClient checks pass, but live host loopback and Streamlit HTTP reachability remain unverified.
- OpenAI credentials were configured but `api.openai.com` did not resolve. No live model, RAG, or answer-citation test was run in this follow-up. No secret was printed.
- No SQLite or Chroma data was changed. Full suite audit writes were disabled in-process; no ingestion, collection promotion, or pointer switch was run.

### Final rerun after four-role API coverage (2026-12-16)

- Added API regressions for authenticated own-profile projection across EMPLOYEE, MANAGER, HR_ADMIN, and PAYROLL_ADMIN, and for own leave-history behavior including PAYROLL_ADMIN denial. These tests resolve identities through the existing demo identity table and do not print record values.
- Focused suite: **68 passed, 1 warning, 47.20s**.
- Full offline suite: **92 passed, 1 skipped, 6 warnings, 55.86s**. The skipped test remains the opt-in live RAG test; it was not counted as a pass.
- The new API coverage only exercises local TestClient requests. It does not remove the live loopback API, container, or model-backed verification blockers recorded above.

## Targeted NumPy/PyArrow Docker dependency fix (2026-12-16)

- Root cause confirmed from the running Docker frontend versions and lockfile: Python 3.11 selected PyArrow 26.0.1, while NumPy remained 1.26.4. PyArrow 26 requires NumPy 2.0+, causing `st.dataframe()` conversion to fail. The previous lock split was PyArrow 25.0.1 below Python 3.11 and 26.0.1 for Python 3.11+.
- Pinned `numpy==1.26.4` and `pyarrow==25.0.1` as direct project dependencies. `uv lock` regenerated the lock to a single PyArrow 25.0.1 selection; no 26.0.1 package record remains. Dockerfile continues to install with `uv sync --frozen --no-dev`; its build smoke check now creates a PyArrow table from a NumPy array, matching the frontend failure path.
- Updated `tests/security/test_frontend_navigation.py` to assert NumPy-to-PyArrow table conversion. No application, authentication, authorization, database, Chroma, or leave-page business logic changed.
- `uv lock --check` — **PASS**, 174 packages resolved. `uv pip check --python .venv\Scripts\python.exe` — **PASS**, 151 packages compatible. Local versions: NumPy 1.26.4, PyArrow 25.0.1. Direct conversion — **PASS**. Focused regression — **PASS, 1 passed**. Frontend module — **PASS, 11 passed**.
- Docker was not rebuilt, stopped, or restarted. Runtime confirmation on Python 3.11 remains pending review and a later rebuild. The local test interpreter is Python 3.10, so this run verifies the installed local pair and lock metadata, not execution inside the Python 3.11 image.

## Employee AI self-reference fix (2026-12-16)

- Root cause: `employee_target_denial` treated every foreign employee ID in a prompt as an explicit cross-employee target, even when the request said “my profile/leave/payslip”. Also, `resolved_employee_ids` inserted the authenticated self ID for Managers only, not Employees. The working standalone pages bypass this graph prompt-resolution path and pass the authenticated ID directly.
- Employee self-references now resolve to the authenticated identity's employee ID in the graph. A conflicting prompt-supplied employee ID is ignored only when self-reference is explicit. A foreign target without self-reference still fails in classifier preflight before tools/repository business reads/LLM invocation.
- Added `tests/security/test_employee_self_reference.py`, exercising the FastAPI `/chat` route into LangGraph for Employee own profile, leave balance, leave history and payslip; foreign profile and leave denial before tools and reads; and self-reference with a conflicting ID. Repository role checks and existing standalone routes are unchanged.
- Focused suite with audit writes disabled: **25 passed, 1 warning, 2.65s**. Full offline suite with audit writes disabled: **99 passed, 1 skipped, 6 warnings, 52.81s**. The skipped test is opt-in live RAG; no live model workflow was executed.
- Docker and stored SQLite/Chroma business data were not intentionally modified. No Docker rebuild/restart was performed.

### Commands

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/security/test_api_read_pages.py','tests/security/test_frontend_navigation.py','tests/security/test_role_security_fixes.py','tests/security/test_graph_workflow_security.py']))"
$env:RUN_LIVE_RAG_TESTS=''; $env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider']))"
$env:UV_CACHE_DIR = Join-Path $env:TEMP 'deccan-hr-audit-uv-cache'; uv lock --check
$env:UV_CACHE_DIR = Join-Path $env:TEMP 'deccan-hr-audit-uv-cache'; uv pip check --python .venv\Scripts\python.exe
.venv\Scripts\python.exe scripts\validate_db.py data\database\deccan_hr.sqlite
docker compose config --quiet
docker compose config --services
docker compose config --format json
docker compose build
```
