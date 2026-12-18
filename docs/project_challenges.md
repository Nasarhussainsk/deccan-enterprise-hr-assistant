# Project challenges and engineering decisions

This document separates confirmed implementation issues from design challenges inferred from current code/tests. The project folder has no `.git` metadata, so individual historical commits and exact changed-file lists could not be independently reconstructed. Dated status and test evidence below come from the checked-in `BUILD_PROGRESS.md`, current source, and regression tests. No unrecorded incident or performance result is asserted.

## 1. Keeping HR authorization outside the language model

**Type:** Confirmed engineering requirement and implementation challenge.

- **Problem:** A conversational request can mention an employee, role, team, payroll fact, or policy. The model must not decide whether those records may be retrieved.
- **Why it is difficult:** User wording is open-ended, while the database defines a matrix of table scope, role, columns, and manager relationships. Tool descriptions alone are not enforcement.
- **Investigation:** Inspected SQLite `access_rules`, repository projections, identity resolution, graph preflight, and API/tool tests. Current evidence appears in `docs/access_control_matrix.md`, `docs/security_remediation.md`, and authorization/graph regression tests.
- **Root cause/design insight:** Authorization needed to exist at multiple deterministic boundaries: authenticated identity, graph preflight, repository/retriever, and evidence validation. A “secure prompt” cannot provide that guarantee.
- **Solution in the current code:** `Identity` is resolved server-side; `Authorizer` reads current access rules; repositories use parameterized SQL and explicit projections; graph evidence is checked before the coordinator and again in the final validator.
- **Files involved:** `security/identity.py`, `security/authorization.py`, `agents/workflow_security.py`, `agents/graph.py`, `database/repository.py`, `tools.py`.
- **Testing evidence:** `test_authorization.py`, `test_graph_workflow_security.py`, `test_api_identity.py`, `test_api_read_pages.py`, and four-role tests in `test_role_security_fixes.py` exercise allow and denial behavior. Historical suite counts are recorded in `BUILD_PROGRESS.md`.
- **Learning:** Treat the model as an untrusted planner/presenter. Every operation boundary must be authorized by ordinary code using trusted identity and source rules.

## 2. Self-reference, negation, and cross-employee detection

**Type:** Confirmed bug-fix area, evidenced by dated remediation notes and regression tests.

- **Problem:** Phrases such as “my own profile,” “my authenticated identity,” or “do not access another employee” can appear alongside employee identifiers and private-data terminology. A simplistic keyword detector may deny a valid self-request or misroute it.
- **Why it happened:** Natural language combines self-reference, a foreign-looking ID, and negated or coordinated clauses. Detecting “another employee” without clause scope creates false positives; trusting any prompt ID creates an unsafe target override.
- **Investigation:** Followed requests through `employee_target_denial`, `graph_authorization_denial`, `resolved_employee_ids`, classifier routing, and tool invocation. Regression tests assert both denied and allowed paths and check no unauthorized tool/read/model activity on denials.
- **Root cause:** Self-reference and negation are distinct signals and must be interpreted with clause/contrast boundaries. The authenticated identity must take precedence on explicit own-record intent; negative mention alone must not become a foreign request.
- **Solution:** Deterministic clause-aware helpers preserve explicit self-targets, maintain positive foreign-request denial, and treat a negated-only instruction as an acknowledgement rather than data retrieval.
- **Files involved:** `agents/workflow_security.py`, `agents/graph.py`, `tests/security/test_employee_self_reference.py`, `test_graph_workflow_security.py`, `test_payroll_admin_graph_routing.py`, `test_role_security_fixes.py`.
- **Testing evidence:** Tests cover long Employee self-profile wording, conflicting foreign IDs, negated references, positive foreign intent after contrast, mixed own/foreign requests, Manager own profile, and Payroll Admin own payslip clauses.
- **Learning:** Security language processing should be conservative, explicit, and regression-driven. Preserve the denial for positive foreign intent while testing negation separately.

## 3. Manager direct-report scope and Payroll Admin assignment limits

**Type:** Confirmed security corrections; the need for clear relational scope is also a design challenge.

- **Problem:** A Manager's role cannot imply access to everyone in a department, and Payroll Admin's table-level `all` rule does not identify which employees are assigned to that administrator.
- **Why it is difficult:** Team identity is relational and must be based on `employees.manager_id`. The current schema contains no payroll assignment table.
- **Investigation:** Reviewed SQLite schema/access rules, identity construction, repository query predicates, graph target resolution, and actual MCP stdio behavior. The current source and tests explicitly encode these limits.
- **Root cause:** A role or table rule alone is not sufficient proof for every requested target; relationship/assignment evidence is operation-specific.
- **Solution:** Manager direct-report IDs/names are loaded from the trusted relationship and supported queries use that scope. Dedicated Manager directory output is fixed to ID, name, department, and designation. PAYROLL_ADMIN cross-employee payslips fail closed before payroll selection; own payslips continue to work. MCP own-leave passes the principal's own employee ID explicitly.
- **Files involved:** `database/repository.py`, `security/identity.py`, `agents/workflow_security.py`, `agents/graph.py`, `mcp_server.py`, `mcp/client.py`.
- **Testing evidence:** `test_manager_direct_report_directory.py`, `test_role_security_fixes.py`, `test_authorization.py`, `test_payroll_admin_graph_routing.py`, and actual stdio calls in role/MCP tests cover authorized direct reports, foreign targets, own payslips, and fail-closed payroll.
- **Learning:** Do not infer assignments from broad permissions. Model the relationship explicitly before adding access.

## 4. Handbook chapter boundaries and metadata-aware retrieval

**Type:** Confirmed RAG parser correction and ongoing retrieval-quality challenge.

- **Problem:** Text on a PDF page could be assigned to the wrong chapter (including Appendix D) when contents-page mentions or repeated chapter titles were mistaken for a chapter boundary. PDF page and printed page can also diverge.
- **Why it happened:** Matching a chapter title anywhere on a page does not prove that page is the actual numbered chapter heading. A bad chapter start propagates to every later chunk's metadata.
- **Investigation:** Compared original PDF page text, SQLite handbook chapter/section starts, parser boundary logic, page 22 metadata, and persisted retrieval tests. `test_rag_retrieval.py` has a page-22 regression; the rebuild validator checks required leave-policy IDs and excludes Appendix D metadata there.
- **Root cause:** Chapter matching had to require the numbered heading and nearby title on the same page, and must preserve the one-based PDF page separately from printed-page metadata.
- **Solution:** `_find_chapter_heading_page()` checks the combined heading and title; parser uses database page starts when present, and the staged rebuild validates metadata before promotion. Collection promotion uses a retained backup and atomic manifest switch.
- **Files involved:** `rag/ingestion.py`, `rag/rebuild.py`, `rag/store_lifecycle.py`, `scripts/rebuild_handbook.py`, `tests/security/test_handbook_ingestion.py`, `test_rag_retrieval.py`, `test_rag_rebuild.py`.
- **Testing evidence:** Parser tests cover all 203 database policy IDs and tier/page metadata; rebuild tests cover validation, backup, promotion, rollback; page 22 has a dedicated regression. Live retrieval is separately gated.
- **Learning:** Retrieval quality starts with source parsing and metadata correctness, and a collection should not be promoted until a real validation procedure passes.

## 5. Streamlit navigation and page behavior

**Type:** Confirmed frontend bug-fix area / design challenge documented in build progress.

- **Problem:** Dashboard buttons and the sidebar radio share Streamlit's rerun/state lifecycle. Changing a widget-bound key after the widget is created can produce state errors or land on the wrong page.
- **Why it happened:** Streamlit executes the script again after interactions; callback order matters when a radio is keyed to session state.
- **Investigation:** Exercised each role's dashboard shortcuts and destination pages using Streamlit AppTest with mocked API responses.
- **Root cause:** Navigation state was changed in the same script pass after the radio had already been instantiated.
- **Solution:** `_queue_question()` and `_navigate()` set the target in callbacks before the sidebar radio is recreated on rerun.
- **Files involved:** `frontend.py`, `tests/security/test_frontend_navigation.py`.
- **Testing evidence:** AppTest checks role-visible navigation, dashboard callback destinations, citation rendering, widget compatibility, and all visible page rendering using synthetic payloads. A browser/desktop/mobile visual inspection is a separate task.
- **Learning:** Streamlit UI callbacks and session-state mutation order are part of functional behavior and need explicit tests.

## 6. NumPy/PyArrow compatibility and locked Docker dependencies

**Type:** Confirmed dependency issue and remediation recorded in `BUILD_PROGRESS.md`.

- **Problem:** The running Docker frontend reported NumPy 1.26.4 with PyArrow 26.0.1; Streamlit dataframe rendering failed because that PyArrow version required NumPy 2 or later.
- **Why it happened:** The lock selected a Python-version-dependent PyArrow 26 for Python 3.11 while NumPy remained pinned at 1.26.4. Earlier Docker dependency installation could drift from the local lock.
- **Investigation:** Compared runtime versions, lock markers, project pins, Docker installation commands, and a NumPy-to-PyArrow table conversion.
- **Solution:** Pin NumPy 1.26.4 and PyArrow 25.0.1, regenerate the lock, use `uv sync --frozen --no-dev` in Docker, and run a conversion smoke check during image build.
- **Files involved:** `pyproject.toml`, `uv.lock`, `Dockerfile`, `tests/security/test_frontend_navigation.py`.
- **Testing evidence:** The local conversion test and dependency checks passed in historical runs; the regression is part of the frontend test suite. Docker image build/runtime has not been reverified after the fix because Docker engine access was blocked.
- **Learning:** A successful local install does not prove a container has the same dependency graph; lock consumption must be explicit and the failing conversion should be tested directly.

## 7. MCP stdio lifecycle and identity propagation

**Type:** Confirmed architecture decision plus unresolved production integration limitation.

- **Problem/design concern:** MCP uses stdio, so it needs a client-owned subprocess lifecycle. A permanently running HTTP-style Compose service would not match this transport. It also needs a trusted principal that cannot come from tool arguments.
- **Investigation:** Inspected `mcp/client.py`, `mcp_server.py`, Compose services, and subprocess-based tests that initialize a session, discover tools, and call them.
- **Solution:** Keep the server as an on-demand subprocess; pass only the locally resolved principal through backend-controlled process configuration; expose only two own-record tools; reuse repository authorization. Compose contains only API and frontend.
- **Files involved:** `mcp/client.py`, `mcp_server.py`, `docs/mcp_tools.md`, `docker-compose.yml`, `tests/security/test_mcp_security.py`, `test_role_security_fixes.py`.
- **Testing evidence:** Tests exercise actual stdio tool discovery and invocation. Production service-to-service/OIDC identity propagation is not implemented or verified.
- **Learning:** Protocol transport and identity lifecycle must be designed together; a demo process environment variable is not a production delegation mechanism.

## 8. Role-based workflows and graph routing

**Type:** Design challenge with confirmed regression coverage.

- **Problem:** The same words can refer to own data, a direct report, an HR-wide operation, handbook policy, or an unsupported operation. Routing payroll intent before own-profile intent, for example, can select the wrong tool.
- **Why it is difficult:** One graph must handle multiple roles and policy/data/mixed requests without widening permissions or pretending missing operations exist.
- **Investigation:** Tests exercise the graph with synthetic identities and inspect selected operations, tool calls, database reads, and model invocations.
- **Solution:** Keep five graph nodes, route requests with deterministic helpers, use dedicated tools for implemented operations, and return explicit unsupported responses for absent payroll summary/components/processing-status and headcount.
- **Files involved:** `agents/graph.py`, `agents/workflow_security.py`, `tools.py`, `tests/security/test_payroll_admin_graph_routing.py`, `test_hr_admin_read_workflows.py`, `test_graph_workflow_security.py`.
- **Testing evidence:** Focused graph tests assert own-profile/payslip combined dispatch, Manager training and leave boundaries, HR Admin training/performance, and absence of tool/model calls for selected denials/unsupported cases.
- **Learning:** Classification is not permission. A route is valid only if a matching authorized repository operation exists.

## 9. Four-role testing and safe sample-data handling

**Type:** Ongoing engineering design challenge, supported by the test layout and run notes.

- **Problem:** A happy-path test for one role can miss data exposure or false denial for another. Some API tests also write audit events to the supplied sample database.
- **Why it is difficult:** Each role has different table scopes, columns, handbook tiers, and relationships; a “read test” may still mutate audit state.
- **Investigation:** The test suite is separated by identity, authorization, graph, API, frontend, RAG, and MCP areas. `docs/testing.md` documents disabling audit writes in-process or using disposable data for test runs.
- **Solution:** Use synthetic identities, test both allowed and denied paths for all four roles, check columns and pre-operation denials, and treat live/optional tests separately. Preserve original DB and Chroma data during routine tests.
- **Files involved:** All `tests/security/test_*.py`, `docs/testing.md`, `BUILD_PROGRESS.md`.
- **Testing evidence:** Build progress records multiple dated suite runs; the user-provided project brief also reports a historical 100-pass focused run and 15-pass frontend run. Neither is a new run in this documentation task.
- **Learning:** Test counts need the command, scope, date, skip/block status, and side-effect story to be meaningful.

## 10. Challenges not established by available evidence

- **Production OIDC integration:** JWT validation code and mocked tests exist, but no live identity provider configuration or end-to-end validation is recorded. This is a pending integration, not a completed incident/fix.
- **LangSmith tracing:** Configuration hooks exist; no trace inspection or evaluation result is recorded. Do not describe tracing as verified.
- **Docker deployment/runtime:** Compose syntax is validated, but the recorded build/start attempt was blocked by Docker Desktop engine permissions. Do not claim the container fix or persistence was runtime-verified.
- **POSH, medical/EAP, and case-owner data:** The supplied schema lacks POSH/medical/EAP source tables and an explicit disciplinary case-owner source. There is no verified incident to narrate; these are unsupported data/design limits.
- **Performance and scaling:** No load/performance benchmark is recorded. Do not claim throughput, latency improvement, or horizontal scalability.

## Five strongest interview stories

These STAR outlines are interview prompts; keep them in your own voice and do not claim undocumented dates/commit details.

### 1. Stop a foreign employee request before retrieval

- **Situation:** An Employee assistant must answer own-data questions without exposing another person's private data.
- **Task:** Resolve self-reference securely and deny true foreign targets before protected work.
- **Action:** Bind self-reference to authenticated `Identity`, add deterministic target checks, retain repository enforcement, and write positive/negative regression cases including conflicting IDs and negation.
- **Result:** Tests verify own paths and foreign-denial paths, including zero unauthorized tool/database/model work in covered scenarios. No database permission was broadened.
- **Skills shown:** Threat modeling, identity flow tracing, security testing, conservative natural-language handling.

### 2. Fail closed on Payroll Admin employee assignment

- **Situation:** The payroll table rule is `all`, but the schema has no payroll assignment mapping.
- **Task:** Preserve own payslip access while avoiding an unsupported assumption about other employees.
- **Action:** Inspect schema/rules and enforce the own-employee target in the repository before selecting payroll rows; test API, tools, graph, and MCP own-record behavior.
- **Result:** Own payslip continues; cross-employee lookups fail closed until an assignment source is approved. Test evidence is in role-security and Payroll Admin routing suites.
- **Skills shown:** Schema-driven access control, fail-closed design, authorization consistency.

### 3. Correct handbook page/chapter metadata before promoting an index

- **Situation:** A chapter-heading false match could attach incorrect chapter metadata to chunks, making citations and access tiers unreliable.
- **Task:** Fix the parser source instead of editing persisted metadata and protect the current Chroma collection during correction.
- **Action:** Require chapter number and nearby title on the same page, test page 22/Chapter 07 metadata, stage a new collection, validate, back up, atomically switch pointer, and retain rollback.
- **Result:** Parser/rebuild tests cover metadata validation and rollback; a live retrieval test is separately gated. Do not claim any unrecorded retrieval score.
- **Skills shown:** RAG data quality, metadata reasoning, safe data migration, recovery design.

### 4. Make Streamlit navigation deterministic

- **Situation:** Dashboard shortcut clicks interacted with a radio widget bound to session state and could cause rerun/state issues.
- **Task:** Preserve all pages and map every role's shortcut to the intended destination.
- **Action:** Move navigation changes into callbacks that execute before the keyed radio is recreated and exercise routes with AppTest.
- **Result:** Tests assert the expected destination for each role shortcut and page rendering with mocked responses. Browser-level visual behavior is not claimed by those tests.
- **Skills shown:** UI state modeling, framework-specific debugging, regression testing.

### 5. Make dependency resolution match the Docker runtime

- **Situation:** A Docker frontend paired NumPy 1.26.4 with incompatible PyArrow 26.0.1 during Streamlit table rendering.
- **Task:** Make the lock and Docker install consistent and add a direct regression for the failing conversion.
- **Action:** Pin compatible versions, regenerate lock, have Docker use `uv sync --frozen`, and add the conversion smoke test.
- **Result:** Local/lock validation is recorded as passed; Docker build/runtime remains blocked and must be stated as unverified.
- **Skills shown:** Dependency diagnosis, reproducible builds, honest validation reporting.

### Behavioral framing

For each story, explain your role as the project builder, name the evidence you inspected, describe the decision and trade-offs, and state exactly what was tested. Avoid saying “fixed in production,” “fully secure,” “zero latency,” or “deployed” unless you have evidence for those claims.
