# Project file guide

This guide describes project-owned source, tests, documents, data definitions, and configuration found in the repository when this guide was written. It excludes `.venv`, Python caches, pytest caches, third-party packages, generated Chroma internals, and binary implementation details. The local `.env` is a private runtime file and is intentionally not read, reproduced, or documented by value.

## Folder map

| Folder | Purpose |
|---|---|
| `src/hr_assistant/` | Streamlit UI, FastAPI routes, graph orchestration, security, repository, RAG, tools, and MCP code. |
| `tests/security/` | Identity, authorization, role, API, graph, RAG, MCP, and frontend regression tests. |
| `docs/` | Architecture, operations, access rules, RAG lifecycle, tests, and interview materials. |
| `scripts/` | Local database inspection/validation and handbook build/maintenance utilities. |
| `data/source/` | Source handbook, extracted text, schema, and source database notes. |
| `data/database/` | Working synthetic SQLite database used by the application. |
| `data/vectorstore/` | Persistent Chroma collections and active/rollback lifecycle data; contents are generated and are not enumerated here. |

## Application source: `src/hr_assistant/`

### API and application configuration

**File:** `src/hr_assistant/main.py`

- Purpose: Defines the FastAPI application, request models, HTTP endpoints, and trusted identity resolution.
- Main responsibility: Maps local demo tokens or configured bearer JWT subjects to active database identities; provides health, demo login, `/me`, profile, Manager directory, leave, payslip, handbook, chat, and ingestion-status routes.
- Important classes/functions: `Login`, `Chat`, `identity`, `health`, `demo_personas`, `login`, `me`, `profile`, `manager_direct_reports`, `own_leave_balances`, `own_leave_history`, `own_payslip`, `handbook_catalog`, `handbook_search`, `chat`, `ingestion_status`.
- Dependencies: `config.settings`, `database.connection.connect`, `database.repository.HRRepository`, `agents.graph.build_graph`, `security.identity.AuthorizationError`.
- Files it interacts with: Calls `repository.py`, which calls `connection.py`; chat creates `agents/graph.py`; handbook routes use `security/authorization.py` and `rag/retriever.py`.
- Role in request execution: First protected server boundary after the HTTP request. It resolves trusted identity and never treats request-body employee IDs or roles as authenticated claims.
- Why this file matters: It is where frontend HTTP flows meet role resolution and backend operations.

**File:** `src/hr_assistant/config.py`

- Purpose: Central environment-backed application settings.
- Main responsibility: Defines OpenAI models/key, paths for SQLite/PDF/Chroma, demo-auth and OIDC settings, optional tracing settings, and API defaults through Pydantic Settings.
- Important classes/functions: `Settings`, singleton `settings`.
- Dependencies: `pydantic-settings`; reads the `.env` file if present.
- Files it interacts with: `main.py`, `database/connection.py`, `rag/retriever.py`, `agents/graph.py`, and ingestion/rebuild modules.
- Role in request execution: Supplies configuration to service modules without hardcoding credentials in application code.
- Why this file matters: Keeps runtime configuration in one place and gives `.env.example` a matching contract.

**File:** `src/hr_assistant/logging_config.py`

- Purpose: Configures structured console logging.
- Main responsibility: Sets a shared timestamp/level/logger format and root INFO logger.
- Important classes/functions: `configure_logging`.
- Dependencies: Python `logging`.
- Files it interacts with: Called at FastAPI startup in `main.py`.
- Role in request execution: Establishes application logs; sensitive values should not be included by callers.
- Why this file matters: Keeps logging setup consistent and separate from business logic.

**File:** `src/hr_assistant/frontend.py`

- Purpose: Implements the Streamlit application and all role-visible pages.
- Main responsibility: Local sign-in UX, branded shell/sidebar, dashboard shortcuts, chat, profile, handbook, leave, payslip, Team Reports, and HR Admin directory search. It calls FastAPI using `requests` and does not connect directly to SQLite.
- Important classes/functions: `_api_get`, `_api_chat`, `_nav_for_role`, `_render_login`, `_render_sidebar`, `_dashboard`, `_queue_question`, `_navigate`, `_chat_page`, `_profile_page`, `_leave_page`, `_payslip_page`, `_handbook_page`, `_operation_page`, `main`.
- Dependencies: Streamlit, requests, API URL environment setting, and HTML escaping for user/data strings.
- Files it interacts with: FastAPI routes in `main.py`; styling and page navigation are held in the same module.
- Role in request execution: Converts user interaction into authenticated HTTP requests and renders only the response payloads returned by the API.
- Why this file matters: It is the presentation layer and preserves role-aware navigation without owning authorization decisions.

**File:** `src/hr_assistant/__init__.py`

- Purpose: Marks `hr_assistant` as a Python package.
- Main responsibility: Package import boundary; currently no additional runtime symbols.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: All modules imported as `hr_assistant.*`.
- Role in request execution: Enables stable package imports.
- Why this file matters: Provides the top-level import package used by Uvicorn and scripts.

### Agents and workflow security

**File:** `src/hr_assistant/agents/graph.py`

- Purpose: Builds and compiles the LangGraph assistant workflow.
- Main responsibility: Classifies requests, applies preflight, routes policy/data/mixed flows, invokes LangChain tools, coordinates validated evidence with the OpenAI chat model, appends structured citations, and performs final validation.
- Important classes/functions: `AssistantState`, `build_graph`, internal `classify`, `research`, `analyze`, `coordinate`, `validate`, `route`, `_unsupported_payroll_reports`, `_unsupported_payroll_message`.
- Dependencies: LangGraph, LangChain OpenAI/messages, settings, `workflow_security`, `tools.make_tools`, `Authorizer`, repository connections, and RAG tool calls.
- Files it interacts with: `workflow_security.py`, `tools.py`, `security/authorization.py`, `database/repository.py`, `rag/retriever.py`, and ultimately `main.py`.
- Role in request execution: Runs five nodes in order as needed: Classifier, Policy Researcher, Data Analyst, Coordinator, Response Validator. Mixed requests pass through policy and data branches; the classifier can terminate into denied/unsupported/acknowledgement output before protected work.
- Why this file matters: It separates language-model orchestration from deterministic authorization and evidence checks.

**File:** `src/hr_assistant/agents/workflow_security.py`

- Purpose: Holds deterministic, graph-level authorization and evidence validation helpers.
- Main responsibility: Detects foreign targets, distinguishes negated references from positive access intent, resolves self/direct-report targets from trusted identity, identifies supported request categories, and validates source metadata and projections before model context.
- Important classes/functions: `_normalized`, `_is_negated_other_person_reference`, `_has_positive_payroll_intent`, `is_negated_other_person_only_instruction`, `manager_direct_report_directory_request`, `employee_target_denial`, `requested_employee_ids`, `resolved_employee_ids`, `employee_policy_only`, `policy_question_without_data_target`, `graph_authorization_denial`, `directory_query_name`, `_allowlisted_columns`, `validate_evidence_before_llm`.
- Dependencies: Standard library regex/normalization and trusted `Identity`; source access rules are inspected using database connections in evidence validation.
- Files it interacts with: Called by `graph.py`; tests in employee self-reference, graph security, role security, and Payroll Admin routing exercise it.
- Role in request execution: Preflight occurs before graph tool creation for disallowed targets. Evidence validation is also used before the coordinator and at final validation.
- Why this file matters: Natural-language text is ambiguous; deterministic scope checks keep the model from deciding authorization.

**File:** `src/hr_assistant/agents/__init__.py`

- Purpose: Package marker for graph/orchestration code.
- Main responsibility: Enables `hr_assistant.agents.*` imports.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: `graph.py`, `workflow_security.py`.
- Role in request execution: Import boundary only.
- Why this file matters: Keeps agent modules organized as a package.

**File:** `src/hr_assistant/api/__init__.py`

- Purpose: Package marker for API-related code.
- Main responsibility: Enables imports under `hr_assistant.api`; the current FastAPI application and routes are defined in `main.py` rather than split into router modules here.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: `main.py` and other application modules.
- Role in request execution: Import boundary only.
- Why this file matters: Keeps the API namespace available; it does not imply that route definitions are currently implemented in this package.

### Security and data access

**File:** `src/hr_assistant/security/identity.py`

- Purpose: Defines the immutable trusted identity passed between backend layers.
- Main responsibility: Carries user ID, username, employee ID, role, access tier, and server-loaded Manager direct-report references; defines `AuthorizationError`.
- Important classes/functions: `Identity`, `AuthorizationError`.
- Dependencies: Python `dataclasses`.
- Files it interacts with: Created from `repository.py`, passed by `main.py` to graph/tools, and used by `authorization.py` and `workflow_security.py`.
- Role in request execution: Establishes server-side principal context used by every protected operation.
- Why this file matters: Prevents identity fields from being treated as ordinary user-supplied chat arguments.

**File:** `src/hr_assistant/security/authorization.py`

- Purpose: Central helper for role/table rules and handbook tiers.
- Main responsibility: Reads `access_rules`, requires row scope for own/direct-report operations, and maps role tier to allowed handbook tiers.
- Important classes/functions: `Authorizer.scope`, `Authorizer.require`, `Authorizer.handbook_tiers`.
- Dependencies: SQLite connection and `Identity`/`AuthorizationError`.
- Files it interacts with: Used by repository/RAG and graph evidence validation.
- Role in request execution: Provides a consistent source-backed authorization check immediately before protected reads/retrieval.
- Why this file matters: It treats SQLite rules as authoritative and fails closed when a rule is absent.

**File:** `src/hr_assistant/security/__init__.py`

- Purpose: Package marker for security helpers.
- Main responsibility: Enables `hr_assistant.security.*` imports.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: `identity.py`, `authorization.py`, graph and API modules.
- Role in request execution: Import boundary only.
- Why this file matters: Keeps identity and authorization modules grouped.

**File:** `src/hr_assistant/database/connection.py`

- Purpose: Creates SQLite connections to the configured database.
- Main responsibility: Resolves `DATABASE_PATH`, defaults to `mode=ro`, configures `sqlite3.Row`, and enables foreign keys.
- Important classes/functions: `connect(readonly=True)`.
- Dependencies: `sqlite3`, `pathlib`, `config.settings`.
- Files it interacts with: `repository.py`, `authorization.py`, API, graph, and tools.
- Role in request execution: Shared database connection entry point; audit code explicitly uses its separate write path when needed.
- Why this file matters: Makes read-only access the normal business-data behavior.

**File:** `src/hr_assistant/database/repository.py`

- Purpose: Implements authorized, parameterized HR data operations.
- Main responsibility: Resolves identities; audits decisions; retrieves own/authorized profiles, balances, payslips, history, safe directories, direct-report summaries, HR Admin training/performance, and authorized expense status.
- Important classes/functions: `HRRepository.identity`, `identity_by_subject`, `audit`, `own_profile`, `employee_profile`, `leave_balances`, `latest_payslip`, `directory`, `manager_direct_report_directory`, `leave_history`, `manager_pending_leave`, `manager_training`, `hr_admin_training_records`, `hr_admin_performance_ratings`, `expense_status`.
- Dependencies: SQLite, `Authorizer`, `Identity`, and `AuthorizationError`.
- Files it interacts with: `connection.py`, `authorization.py`, `main.py`, `tools.py`, and MCP server.
- Role in request execution: Final application-owned data authorization boundary before SQL; queries use explicit projections and parameters.
- Why this file matters: Keeps query scope and column exposure out of prompts and frontends. PAYROLL_ADMIN cross-employee payslip access is rejected even though the table rule is broad, because the schema has no assignment source.

**File:** `src/hr_assistant/database/__init__.py`

- Purpose: Package marker for database code.
- Main responsibility: Enables imports from `hr_assistant.database`.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: `connection.py`, `repository.py`.
- Role in request execution: Import boundary only.
- Why this file matters: Provides a stable package namespace.

### LangChain tools

**File:** `src/hr_assistant/tools.py`

- Purpose: Declares the current LangChain tools used by graph workflows.
- Main responsibility: Creates 14 tools bound to the trusted identity; wraps repository operations for policy lookup/search, profile, employee profile, leave, payslip, manager reports, HR Admin training/performance, direct-report directory, expense status, and employee directory.
- Important classes/functions: `make_tools`; tool names are `handbook_search`, `policy_id_lookup`, `own_profile`, `employee_profile`, `leave_balance`, `latest_payslip`, `leave_application_history`, `manager_pending_leave`, `manager_training_status`, `hr_admin_training_records`, `hr_admin_performance_ratings`, `manager_direct_report_directory`, `expense_claim_status`, `employee_directory`.
- Dependencies: LangChain `@tool`, `HRRepository`, `connect`, `rag.retriever.search`, and `lookup_policy`.
- Files it interacts with: Called lazily by `graph.py`; repository methods query SQLite; MCP has its own two-tool server and does not reuse these LangChain wrappers.
- Role in request execution: Gives orchestration typed callable operations while repository methods remain responsible for authorization.
- Why this file matters: It provides a bounded tool interface without arbitrary SQL or mutation operations.

### RAG and collection lifecycle

**File:** `src/hr_assistant/rag/ingestion.py`

- Purpose: Parses the source handbook PDF into searchable chunks.
- Main responsibility: Uses PyMuPDF and SQLite handbook metadata to identify chapter/section/policy boundaries, PDF page indices, printed pages, and access tiers; splits page text into bounded chunks with stable IDs.
- Important classes/functions: `POLICY_ID_PATTERN`, `_compact_heading_text`, `_find_chapter_heading_page`, `parse_handbook`.
- Dependencies: PyMuPDF (loaded when parsing), SQLite, hashlib, regex, project source schema/data.
- Files it interacts with: `scripts/rebuild_handbook.py`, `rag/rebuild.py`, and `database/schema` metadata via `data/database/deccan_hr.sqlite`.
- Role in request execution: Build-time/offline path; ordinary queries do not parse or re-ingest the PDF.
- Why this file matters: Search quality and access safety depend on accurate page and tier metadata.

**File:** `src/hr_assistant/rag/retriever.py`

- Purpose: Loads the active Chroma vector store and performs semantic or exact-policy retrieval.
- Main responsibility: Configures OpenAI embeddings, loads the persistent active collection without silently creating it, derives authorized tiers, filters semantic retrieval, and checks exact policy IDs against SQLite before Chroma access.
- Important classes/functions: `_embeddings`, `build_vector_store`, `ingest`, `_tier_filter`, `search`, `lookup_policy`.
- Dependencies: ChromaDB, `langchain-chroma`, OpenAI embeddings, config, `Authorizer`, `Identity`.
- Files it interacts with: `tools.py`, `main.py` handbook routes, `store_lifecycle.py`, and persistent `data/vectorstore/chroma`.
- Role in request execution: Handbook tool boundary before vector retrieval.
- Why this file matters: It avoids retrieval of tiers the principal cannot access.

**File:** `src/hr_assistant/rag/rebuild.py`

- Purpose: Stages and validates handbook collection rebuilds.
- Main responsibility: Creates a staging collection, compares expected records and metadata, checks tiers/required policies and page 22, runs an Employee annual-leave retrieval check, promotes with backup, and rolls back if post-promotion validation fails.
- Important classes/functions: `create_staged_collection`, `validate_collection`, `validate_employee_annual_leave`, `promote_and_verify`, `rebuild_and_promote`.
- Dependencies: Chroma, ingestion parser, retriever, SQLite access rules, store lifecycle functions.
- Files it interacts with: `scripts/rebuild_handbook.py`, `rag/store_lifecycle.py`, `rag/ingestion.py`, `rag/retriever.py`.
- Role in request execution: Maintenance path, separate from chat-time retrieval.
- Why this file matters: Keeps the active collection recoverable while a new index is evaluated.

**File:** `src/hr_assistant/rag/store_lifecycle.py`

- Purpose: Controls active, backup, promotion, and rollback collection names.
- Main responsibility: Reads/writes the active manifest atomically, uses a process lock, copies and verifies collection records/vectors, promotes by pointer change, and rolls back without deleting collections.
- Important classes/functions: `_root`, `_validate_name`, `read_manifest`, `active_collection_name`, `_promotion_lock`, `_atomic_write_manifest`, `_copy_collection`, `promote_collection`, `rollback_collection`.
- Dependencies: Python file/lock primitives and Chroma PersistentClient.
- Files it interacts with: `retriever.py`, `rebuild.py`, and `scripts/rebuild_handbook.py`.
- Role in request execution: Every retrieval resolves the active collection through the manifest; rebuild commands use it for safe promotion/rollback.
- Why this file matters: Avoids unsafe renaming of Chroma's live persistence directory.

**File:** `src/hr_assistant/rag/__init__.py`

- Purpose: Package marker for RAG modules.
- Main responsibility: Enables imports for retrieval, ingestion, rebuild, and storage lifecycle.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: All files under `rag/`.
- Role in request execution: Import boundary only.
- Why this file matters: Keeps the RAG subsystem grouped.

### MCP

**File:** `src/hr_assistant/mcp_server.py`

- Purpose: Starts the local FastMCP read-only stdio server.
- Main responsibility: Resolves a configured local demo principal and exposes `own_leave_balance` and `own_latest_payslip`; both use repository authorization.
- Important classes/functions: `current`, `own_leave_balance`, `own_latest_payslip`, `mcp`.
- Dependencies: MCP Python SDK, `HRRepository`, `connect`, `AuthorizationError`.
- Files it interacts with: Launched by `mcp/client.py`; accesses repository and database.
- Role in request execution: Runs as an on-demand subprocess over stdio, not as a persistent Docker service.
- Why this file matters: Demonstrates MCP discovery/invocation with bounded own-record tools; local demo identity is not production principal propagation.

**File:** `src/hr_assistant/mcp/client.py`

- Purpose: Implements local MCP client sessions and tool operations.
- Main responsibility: Spawns the module subprocess with a trusted `Identity`, initializes `ClientSession`, lists tools, and invokes a named tool.
- Important classes/functions: `connect_mcp`, `list_tools`, `call_tool`.
- Dependencies: MCP client stdio, `Identity`, `sys`, and environment.
- Files it interacts with: Starts `mcp_server.py`; tests in `test_mcp_security.py` and `test_role_security_fixes.py` exercise the subprocess path.
- Role in request execution: On-demand discovery/call path separate from FastAPI's persistent service process.
- Why this file matters: Illustrates MCP client/server lifecycle and scoped principal handoff.

**File:** `src/hr_assistant/mcp/__init__.py`

- Purpose: Package marker for MCP client helpers.
- Main responsibility: Enables `hr_assistant.mcp.*` imports.
- Important classes/functions: None.
- Dependencies: None.
- Files it interacts with: `client.py`.
- Role in request execution: Import boundary only.
- Why this file matters: Separates client helpers from server entry point.

## Tests: `tests/security/`

Tests use synthetic identities and controlled/mocked model/API paths where possible. The API audit method may write to the working sample database if not disabled or redirected; check `docs/testing.md` before running tests against data you need to preserve.

| Test file | What it validates |
|---|---|
| `tests/security/test_api_identity.py` | Health route, demo identity mapping, rejection of unknown identities/client-supplied role or employee ID, persona source, and mocked bearer/JWKS mapping. |
| `tests/security/test_api_read_pages.py` | Authenticated own-profile/leave/payslip identity binding, role-tier handbook catalog, and denial of restricted exact policy before vector access. |
| `tests/security/test_authorization.py` | Access-rule enforcement for employee, Manager, Payroll Admin, direct reports, and unknown-role fail-closed behavior. |
| `tests/security/test_employee_self_reference.py` | Employee self-reference versus foreign targets, negated clauses, conflicting prompt IDs, and denial before unauthorized operations. |
| `tests/security/test_frontend_navigation.py` | NumPy/PyArrow conversion compatibility, valid Streamlit status widgets, role-specific navigation, source rendering, page rendering, and dashboard callback destinations. |
| `tests/security/test_graph_workflow_security.py` | Fixed profile projection, preflight target denial, evidence validation before LLM, tool invocation, no arbitrary SQL, tier filters, expense scope, and unsupported categories. |
| `tests/security/test_handbook_ingestion.py` | Policy-ID coverage, tier metadata consistency, and separate PDF/printed page metadata. |
| `tests/security/test_hr_admin_read_workflows.py` | HR Admin training/performance projection, role denials, empty results, no target arguments, evidence scope, and preserved Manager training path. |
| `tests/security/test_manager_direct_report_directory.py` | Fixed four-field Manager directory, authenticated manager scoping, empty report, role restriction, negated forbidden fields, and payroll denial. |
| `tests/security/test_mcp_security.py` | Stdio MCP tools, their read-only argument surface, and authenticated own-record behavior. |
| `tests/security/test_payroll_admin_graph_routing.py` | Payroll Admin own-profile/payslip routes, combined supported reads, foreign payroll denial, unsupported reports, and role-routing preservation. |
| `tests/security/test_rag_rebuild.py` | Staging isolation, validation-before-promotion, successful promotion/backup, rollback after failed validation, metadata and tier checks. |
| `tests/security/test_rag_retrieval.py` | Page 22 chapter/policy metadata regression and optional live Employee-authorized Chroma annual-leave retrieval. |
| `tests/security/test_role_security_fixes.py` | Payroll Admin assignment fail-closed behavior, Manager target and direct-report scope, HR Admin profile paths, and actual stdio MCP operations across roles. |

## Scripts: `scripts/`

**File:** `scripts/rebuild_handbook.py`

- Purpose: Command-line interface for staging, validation, promotion, status, rebuild, and rollback.
- Main responsibility: Exposes `stage`, `promote`, `rebuild`, `rollback`, and `status` subcommands without embedding lifecycle logic in the command parser.
- Important classes/functions: `_json`, `main`.
- Dependencies: Chroma PersistentClient, `settings`, RAG parser/rebuild/lifecycle APIs.
- Files it interacts with: `rag/ingestion.py`, `rag/rebuild.py`, `rag/store_lifecycle.py`.
- Role in request execution: Explicit operator action only; not part of app startup.
- Why this file matters: Provides a safe documented path for index maintenance.

**File:** `scripts/ingest_handbook.py`

- Purpose: Compatibility wrapper for handbook ingestion.
- Main responsibility: Calls `rag.retriever.ingest`, which now routes through the safe staged rebuild workflow.
- Important classes/functions: Module entry call to `ingest()`.
- Dependencies: `rag.retriever`.
- Files it interacts with: RAG rebuild and collection lifecycle modules.
- Role in request execution: Manual maintenance path only; do not run during ordinary startup or over a populated collection without an intentional rebuild decision.
- Why this file matters: Preserves a familiar ingestion command while using the protected rebuild lifecycle.

**File:** `scripts/validate_db.py`

- Purpose: Validates integrity and domain constraints in the synthetic SQLite copy.
- Main responsibility: Checks SQLite integrity, FKs, employee hierarchy, leave and payroll consistency, performance/training constraints, and other documented invariants.
- Important classes/functions: `chk` plus checks executed at module level.
- Dependencies: Python `sqlite3`, `datetime`, `collections`.
- Files it interacts with: `data/database/deccan_hr.sqlite` (read by the script).
- Role in request execution: Manual validation command; independent of web request flow.
- Why this file matters: Offers a repeatable integrity check for supplied synthetic data.

**File:** `scripts/inspect_database.py`

- Purpose: Inspects local SQLite schema and data inventory.
- Main responsibility: Prints database structure/counts for documentation and development inspection.
- Important classes/functions: Script-level inspection logic.
- Dependencies: Python SQLite and filesystem APIs.
- Files it interacts with: Configured/source SQLite database and documentation generation/inspection workflow.
- Role in request execution: Developer utility only.
- Why this file matters: Helps confirm actual schema rather than assuming columns or rules.

**File:** `scripts/generate_schema_docs.py`

- Purpose: Generates or updates schema documentation from the SQLite schema.
- Main responsibility: Keeps `docs/database_schema.md` aligned with the database objects.
- Important classes/functions: Script-level schema introspection and rendering.
- Dependencies: Python SQLite and filesystem APIs.
- Files it interacts with: `data/database/deccan_hr.sqlite`, `docs/database_schema.md`.
- Role in request execution: Documentation maintenance only.
- Why this file matters: Reduces drift between access implementation and schema descriptions.

## Data and source artifacts

**File:** `data/database/deccan_hr.sqlite`

- Purpose: Working synthetic HR database, including role mappings, rules, business records, and handbook metadata.
- Main responsibility: Provides the runtime source of truth for identities and `access_rules` as well as structured demo data.
- Important classes/functions: SQLite tables/views are documented in `docs/database_schema.md`; rules are in `access_rules`.
- Dependencies: SQLite; opened by `database/connection.py`.
- Files it interacts with: Repository, authorization, API, graph validation, and parser/rebuild scripts.
- Role in request execution: Structured data source. Do not edit records casually; repository business connections are read-only and audit writes are separate.
- Why this file matters: Authorization and sample answers depend on the actual rows and rules here.

**File:** `data/source/schema.sql`

- Purpose: Human-readable source DDL for the synthetic HR database.
- Main responsibility: Documents table/view definitions, constraints, indices, and inline access-tier notes.
- Important classes/functions: SQL DDL for `employees`, payroll/leave/training/performance, `access_rules`, handbook metadata, and views.
- Dependencies: SQLite schema syntax.
- Files it interacts with: Database documentation and source data README.
- Role in request execution: Reference artifact; runtime permission decisions use actual SQLite data, not this file alone.
- Why this file matters: Makes the data model reviewable without querying a binary database.

**File:** `data/source/database_README.md`

- Purpose: Describes the synthetic data pack, validation, rules, sample personas, and designed cases.
- Main responsibility: Records source-provided semantics and intended use of data.
- Important classes/functions: Tables, persona descriptions, validation and example queries.
- Dependencies: Source SQLite/database pack.
- Files it interacts with: `schema.sql`, project database, validator, and access-control docs.
- Role in request execution: Context for developers/testers, not an authorization authority.
- Why this file matters: Distinguishes synthetic source-data assumptions from application behavior.

**Files:** `data/source/handbook.pdf`, `data/source/handbook_fulltext.md`

- Purpose: Original handbook PDF and extracted full text.
- Main responsibility: The PDF is the source for chunk content; extracted Markdown supports review and indexing inspection.
- Important classes/functions: Not code; PDF pages and policy sections are indexed by the parser.
- Dependencies: PyMuPDF and SQLite `handbook_chapters`/`handbook_sections` metadata.
- Files it interacts with: `rag/ingestion.py`, rebuild scripts, `docs/handbook_inspection.md`, and extracted inventory.
- Role in request execution: The persistent Chroma collection serves derived content at query time; ordinary requests do not parse the source PDF.
- Why this file matters: It is the source material behind policy answers and citations.

## Configuration and local execution files

**File:** `README.md`

- Purpose: GitHub landing page and local quick-start guide.
- Main responsibility: Summarizes capabilities, roles, architecture, security, RAG, MCP, LangSmith status, setup, test commands, and limitations.
- Important classes/functions: None; links to implementation and deeper documentation.
- Dependencies: Markdown renderer for Mermaid diagram support; documented tools for local setup.
- Files it interacts with: Links to `docs/architecture.md`, `docs/architecture.mmd`, this file, interview/challenge guides, and operational docs.
- Role in request execution: None; it helps contributors and reviewers understand and run the app.
- Why this file matters: It is the first project overview seen by GitHub visitors and must distinguish verified behavior from pending work.

**File:** `BUILD_PROGRESS.md`

- Purpose: Chronological build, remediation, and verification log.
- Main responsibility: Records stages, historical commands/results, blocked checks, role/security work, RAG rebuild milestones, and known limitations.
- Important classes/functions: None; it is a dated project-status document.
- Dependencies: Historical outputs and implementation/test artifacts.
- Files it interacts with: Cross-references source/docs/tests and records prior validation outcomes.
- Role in request execution: None.
- Why this file matters: It preserves dated evidence and prevents a historical test result from being mistaken for a current verification. Early phase summaries may be superseded by later dated entries.

**File:** `pyproject.toml`

- Purpose: Project metadata, Python range, direct pinned dependencies, build configuration, and pytest configuration.
- Main responsibility: Defines supported package install and test discovery settings.
- Important classes/functions: `[project]`, `[build-system]`, hatch wheel target, `[tool.pytest.ini_options]`.
- Dependencies: Consumed by `uv`, Hatchling, Docker build, and pytest.
- Files it interacts with: `uv.lock`, `Dockerfile`, `tests/`.
- Role in request execution: Build/install configuration.
- Why this file matters: Declares the direct runtime dependency set and project import/test layout.

**File:** `uv.lock`

- Purpose: Reproducible resolution of direct and transitive Python dependencies.
- Main responsibility: Locks the dependency graph consumed by `uv sync --frozen` and Docker.
- Important classes/functions: Lock records and Python markers; no application symbols.
- Dependencies: Generated/checked by uv against `pyproject.toml`.
- Files it interacts with: Dockerfile, local setup, CI/developer commands.
- Role in request execution: Install-time artifact only.
- Why this file matters: Prevents dependency drift, including the pinned NumPy/PyArrow compatibility pair.

**File:** `Dockerfile`

- Purpose: Builds the local application image from Python 3.11 slim.
- Main responsibility: Installs Linux build tools and pinned uv, syncs from `uv.lock`, runs the NumPy/PyArrow conversion smoke check, copies app/data, and defaults to Uvicorn.
- Important classes/functions: Docker build stages/instructions.
- Dependencies: Docker, Python base image, `pyproject.toml`, `uv.lock`.
- Files it interacts with: `docker-compose.yml`, application source, data.
- Role in request execution: Container image build; Compose overrides command for frontend.
- Why this file matters: Makes the app reproducible with the same lock file, though image execution is currently unverified.

**File:** `docker-compose.yml`

- Purpose: Local two-service topology for API and Streamlit frontend.
- Main responsibility: Binds published ports to loopback, keeps container listeners on `0.0.0.0`, passes `.env`, waits for API health before frontend, and mounts `./data` into API.
- Important classes/functions: `api` and `frontend` service definitions.
- Dependencies: Docker Compose and Dockerfile.
- Files it interacts with: Dockerfile, `.env`, persistent `data/`.
- Role in request execution: Local orchestration; MCP stdio is intentionally not a service.
- Why this file matters: Provides a reproducible local setup and data persistence mount. Compose syntax has been validated; engine runtime/restart is pending.

**File:** `.env.example`

- Purpose: Safe template of supported environment-variable names and defaults.
- Main responsibility: Shows OpenAI model names, local data paths, demo/OIDC settings, tracing flags, and local ports with blank credentials.
- Important classes/functions: Environment variable declarations.
- Dependencies: `config.py`, Docker Compose.
- Files it interacts with: `.env` created locally and ignored by Git.
- Role in request execution: Configuration template only; secrets must be supplied privately.
- Why this file matters: Lets contributors configure the app without committing keys.

**File:** `.gitignore`

- Purpose: Excludes local secrets, environments, caches, and generated data from Git.
- Main responsibility: Prevents accidental tracking of `.env`, virtual environments, and generated local artifacts according to the listed patterns.
- Important classes/functions: Git ignore patterns.
- Dependencies: Git.
- Files it interacts with: Local `.env`, `.venv`, caches, generated vector store/logs.
- Role in request execution: None at runtime.
- Why this file matters: Reduces the risk of committing credentials or machine-specific artifacts.

**File:** `.dockerignore`

- Purpose: Controls which local files are sent in Docker build context.
- Main responsibility: Excludes local-only files/caches as listed in the file.
- Important classes/functions: Docker ignore patterns.
- Dependencies: Docker build.
- Files it interacts with: Dockerfile build context.
- Role in request execution: Build-time only.
- Why this file matters: Limits unnecessary or sensitive build-context content.

**File:** `.vscode/settings.json`

- Purpose: Optional editor workspace settings.
- Main responsibility: Local VS Code behavior; it is not required by the application.
- Important classes/functions: Editor configuration keys.
- Dependencies: VS Code.
- Files it interacts with: Developer workspace only.
- Role in request execution: None.
- Why this file matters: Improves local development consistency; inspect it before changing editor-specific behavior.

## Documentation files: `docs/`

| File | Purpose and relationship |
|---|---|
| `architecture.md` | Text walkthrough of components and request paths; links to Mermaid/SVG diagrams. |
| `architecture.mmd` | Editable detailed system diagram showing requests, security gates, graph, tools, storage, MCP, AI services, and observability status. |
| `project_file_guide.md` | This file inventory and execution-flow reference. |
| `interview_preparation.md` | Project pitches, implementation walkthroughs, technical Q&A, defense answers, and revision checklist. |
| `project_challenges.md` | Evidence-backed engineering challenges, fixes, test evidence, and learning; distinguishes bugs from design choices. |
| `access_control_matrix.md` | Access-rule snapshot, tier mapping, actual scopes/projections, and enforcement notes. Verify against SQLite when rules change. |
| `authentication.md` | Local demo identity and optional OIDC/JWT contract; clearly notes no live provider validation. |
| `database_schema.md` | Generated/manual schema summary and table/view/row-count reference. |
| `frontend_navigation.md` | Role-specific visible pages, supported operations, limits, and manual walkthrough. |
| `handbook_extracted_inventory.md` | Page-by-page extracted handbook text inventory and coverage checks. It is derived review material, not a replacement for the PDF. |
| `handbook_inspection.md` | Source PDF, metadata, parser/page semantics, and remaining document-review limitations. |
| `mcp_tools.md` | MCP tool signatures, local identity behavior, client use, and security limitations. |
| `rag_rebuild.md` | Staging, validation, backup, promotion, status, and rollback commands. |
| `security_remediation.md` | Dated security fixes, test commands, outcomes, and limitations. |
| `source_inventory.md` | Original supplied project/data discovery notes and historical findings; early proposed risks may be superseded by later dated progress entries. |
| `testing.md` | Test, validator, compilation, dependency, Compose, and gated live-RAG commands/results pointer. |

`BUILD_PROGRESS.md` is the chronological implementation/verification log. Some early phase summaries are explicitly marked partial and are superseded by later dated sections; consult the newest dated entry rather than reading an early status in isolation.

## Important execution flows

### 1. User opens the Streamlit application

1. `Dockerfile`/`docker-compose.yml` or a local `uv run streamlit` command starts `src/hr_assistant/frontend.py`.
2. `frontend.py:main()` checks session state; without a session it renders the local demo sign-in.
3. Login calls `POST /auth/demo` in `main.py`; the backend resolves the username with `HRRepository.identity()` from `repository.py` and returns the database-mapped role/identity.
4. The sidebar is built from `_nav_for_role()` and its page callbacks select the existing page.

### 2. User authenticates

1. The frontend obtains the actual local persona list from `/auth/demo/personas` or submits a username to `/auth/demo`.
2. `main.py:login()` calls `HRRepository.identity()`; `repository.py` joins the active user-role/employee mapping and constructs `Identity`.
3. For bearer auth, `main.py:identity()` validates JWT signature/issuer/audience/time claims from the configured JWKS and maps `sub` to a database identity. A live provider is not configured/tested.
4. Later requests resolve the token again; the UI-supplied role label is not an authorization input.

### 3. Employee asks a question

1. `frontend.py:_api_chat()` posts question and local token to `/chat`.
2. `main.py:chat()` resolves trusted identity and calls `build_graph(identity)`.
3. `graph.py` classifier and `workflow_security.py` perform target/intent preflight. A foreign private Employee target is denied before tool creation/retrieval/model work in covered paths.
4. A policy request uses `Policy Researcher` -> `tools.py` handbook tool -> `retriever.py`, which derives SQLite tiers before Chroma. A data request uses `Data Analyst` -> approved tool -> `repository.py`, which rechecks `access_rules` before fixed SQL.
5. Evidence validation occurs before coordinator model context and again in the response-validator node. The API returns answer/sources to the chat UI.

### 4. Manager requests direct reports

1. Identity lookup in `repository.py` loads `direct_report_ids` and names from `employees.manager_id` into trusted `Identity`.
2. `workflow_security.py` resolves or denies target references in the classifier before graph tool construction for disallowed targets.
3. A permitted operation routes through its named LangChain tool and `HRRepository`; repository checks direct-report relationship and operation rule in SQL scope.
4. The dedicated directory repository operation returns only employee ID, name, department, designation. Team leave/training routes are separate from Manager own-record pages/tools.

### 5. HR Admin requests a report

1. FastAPI maps the authenticated identity; role/tier come from SQLite.
2. Graph routes training/performance to no-target-argument HR Admin tools where implemented.
3. Repository requires HR_ADMIN plus the current table `all` rule and returns fixed projections.
4. `validate_evidence_before_llm()` validates the server-generated table/scope/cycle/projection metadata before the coordinator sees results. Headcount remains unavailable without an access rule.

### 6. User asks a handbook question

1. `graph.py` classifier selects policy or mixed flow after security preflight.
2. `tools.py` invokes `retriever.search()` or `lookup_policy()`.
3. `Authorizer.handbook_tiers()` reads the role's access rule and role tier from SQLite; exact policy lookup checks the policy tier before Chroma access.
4. Chroma returns permitted chunks with PDF page, printed page, policy and tier metadata. Graph evidence checks precede the LLM; response sources are returned to Streamlit.

### 7. User requests a payslip

1. Dedicated page calls `/payslip`, or graph routes an approved latest-payslip request to `latest_payslip`.
2. API/graph identity is resolved server-side; callers cannot override it by naming a different employee in a self-reference.
3. `HRRepository.latest_payslip()` enforces the actual table rule and operation-specific cross-employee restrictions before a parameterized payroll query.
4. PAYROLL_ADMIN foreign target is rejected because a trusted employee assignment source is absent. Returned values and citations pass response validation.

### 8. MCP tool discovery and invocation

1. A trusted backend caller creates `Identity` and calls `mcp.client.list_tools(identity)` or `call_tool(identity, name, args)`.
2. `client.py:connect_mcp()` starts `hr_assistant.mcp_server` via stdio subprocess and initializes an MCP session.
3. `mcp_server.py` resolves the local demo principal from process environment, then exposes `own_leave_balance` and `own_latest_payslip`.
4. Both tools call `HRRepository`; no client-supplied employee target is accepted. This is on-demand local demo identity propagation, not production principal delegation.

## Inventory boundary

This inventory includes meaningful owned code, tests, docs, scripts, data definitions, and configuration visible in the project tree. It intentionally omits `.venv`, `.pytest_cache`, `__pycache__`, third-party packages, Chroma internal files, compiled artifacts, and the content of binary files. The local `.env` is deliberately excluded because it may contain secrets. There is no Git repository metadata in the inspected Downloads folder, so source history could not be verified from this copy.
