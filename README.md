# Deccan Enterprise HR Assistant

A local, role-aware HR self-service and handbook assistant built with Streamlit, FastAPI, LangGraph, LangChain, SQLite, and Chroma. The project demonstrates how conversational AI can sit behind deterministic identity and data-access controls instead of being trusted to decide what a user may see.

All supplied HR records are synthetic demonstration data. This is a portfolio application, not a production HR system, legal advice, or a security certification.

## The problem and project goals

HR information is split between structured records (such as leave balances and payslips) and policy documents. A useful assistant needs to answer both kinds of questions while respecting role boundaries. This project explores that design with:

- A conversational interface for handbook questions and supported read-only HR requests.
- Dedicated employee self-service pages for profile, leave, and payslip information.
- Role-scoped manager and HR Admin operations.
- Handbook search with page, section, policy, and access-tier metadata.
- Server-side authorization at the repository and retrieval boundaries.

The technically interesting part is the boundary between natural-language orchestration and protected data: the workflow classifies and routes requests, but SQLite access rules and deterministic checks—not the model—control access.

## Features and role boundaries

| Role | Implemented views and operations | Important boundaries |
|---|---|---|
| `EMPLOYEE` | Own profile, leave balance/history, latest payslip, handbook search, AI assistant | Personal records use authenticated identity. Handbook access is limited to `ALL` tier. Foreign private-data requests are denied. Employee grade/status, training, and performance are not available through current supported operations. |
| `MANAGER` | Own profile/leave/payslip, handbook, Team Reports for authorized direct reports | Direct reports come from `employees.manager_id`. Supported team operations include leave and training/directory use where explicitly routed. Team payroll and unsupported performance operations are denied or unavailable. Handbook access is `ALL` and `MGR`. |
| `HR_ADMIN` | Own pages, safe name-based employee directory, authorized profile lookup, training and performance reads, handbook | HR reads use existing `access_rules` and fixed projections for the implemented operations. Department headcount is not exposed because there is no matching access rule. Sensitive case-owner controls and missing POSH/medical/EAP sources remain limitations. |
| `PAYROLL_ADMIN` | Own profile/payslip, handbook, own leave balance page, supported payroll-related assistant requests | No cross-employee payslip is allowed until a trusted payroll-assignment source exists; the role's broad `all` rule is not treated as an assignment. Leave history, team reports, and unsupported payroll summary/component reports are unavailable. |

The source of truth is the local SQLite `access_rules` table plus operation-specific checks. See [the access-control matrix](docs/access_control_matrix.md) and [frontend navigation guide](docs/frontend_navigation.md) for details.

## Technology stack

| Technology | Use in this project |
|---|---|
| Python | Application, data access, orchestration, tests, ingestion and validation scripts. |
| Streamlit | Local role-aware workspace and dedicated HR pages. It calls the API; it does not access SQLite directly. |
| FastAPI | Authentication/identity resolution and the HTTP boundary for chat and read-only pages. |
| LangGraph | A five-node stateful workflow for classification, policy research, data analysis, response coordination, and final validation. |
| LangChain | Defines typed callable tools that reuse repository and retrieval authorization. |
| OpenAI | Chat model and `text-embedding-3-small` embeddings through LangChain integrations. Credentials are read from local environment configuration. |
| ChromaDB | Persistent local vector storage for page-aware handbook chunks and metadata. |
| SQLite | Synthetic structured HR records, role mappings, handbook metadata, and `access_rules`. Business reads use read-only connections and parameterized queries; audit events use a separate write path. |
| MCP Python SDK | Read-only stdio MCP server and client helpers for on-demand tool discovery and invocation. It is not a persistent Compose service. |
| LangSmith | Optional tracing integration is configured in the application. End-to-end trace inspection has not been verified. |
| Docker / Compose | Reproducible local API and frontend services with persistent `./data` bind mount and loopback-published ports. Docker build/runtime validation remains pending. |

## Architecture

The compact diagram below shows the major components. The editable detailed diagram is [architecture.mmd](docs/architecture.mmd). See [architecture.md](docs/architecture.md) for the request sequence and boundaries.

```mermaid
flowchart LR
  U[Employee / Manager / HR Admin / Payroll Admin] --> UI[Streamlit]
  UI --> API[FastAPI]
  API --> SEC[Server identity + access_rules]
  SEC --> G[Five-node LangGraph]
  G --> SQL[(SQLite)]
  G --> V[(Persistent Chroma)]
  G --> OA[OpenAI]
```

## Security design

- **Identity is server-resolved.** Local demo usernames are mapped to active `users_roles` rows. The API can also validate configured OIDC/JWT claims and maps the verified subject back to SQLite; a live identity provider is not configured.
- **Authorization is deterministic.** Role, employee ID, direct-report relationships, allowed columns, and handbook tiers come from server-side identity and database rules. A prompt or model output cannot grant access.
- **Checks precede protected operations.** Preflight checks reject disallowed requests before tool construction or protected retrieval where applicable. Repository methods check access again before SQL. Handbook tiers are derived before Chroma search, and evidence is revalidated before it reaches the coordinator model.
- **Queries are bounded.** SQL values are parameterized and projections are fixed for implemented operations. There is no arbitrary SQL execution tool.
- **Failures close access.** Missing identity mappings or permission rules fail closed. PAYROLL_ADMIN cross-employee payslips are blocked because no trusted assignment table exists.
- **Data access is primarily read-only.** The SQLite business connection opens in read-only mode; an audit path records decisions separately. No approval or payroll-write workflow is exposed.

These are application design controls and regression-tested behaviors, not a claim of penetration testing, production certification, or complete threat-model coverage. POSH, medical/EAP, and case-owner workflows are not available where the current schema lacks a source or ownership relationship.

## Handbook RAG

`scripts/rebuild_handbook.py` parses the original PDF with PyMuPDF, uses SQLite chapter/section metadata to form page-aware and tier-homogeneous chunks, and stores embeddings in persistent Chroma. The current staged rebuild flow validates chunk counts, policy IDs, PDF/printed page metadata, and SQLite access tiers before promotion. It keeps a retained backup and supports pointer-based rollback.

Semantic search first derives allowed handbook tiers from the authenticated role, then sends a tier filter to Chroma. Exact policy lookup checks the requested policy against SQLite tier metadata before vector-store access. Citations carry handbook title/version, chapter/section, policy ID, PDF page, and printed page when available. A missing or unverified source should not be presented as a factual citation.

The local index is expected to be persistent under `data/vectorstore/chroma`. Inspect it before ingestion. Do not re-ingest an existing collection as part of ordinary startup; use the reviewed [rebuild and rollback procedure](docs/rag_rebuild.md) only when an intentional rebuild is needed.

## LangGraph and LangChain

The graph in `src/hr_assistant/agents/graph.py` keeps five nodes:

1. **Classifier** — deterministic authorization preflight and policy/data/mixed routing.
2. **Policy Researcher** — invokes the authorized semantic-search or exact-policy LangChain tool.
3. **Data Analyst** — invokes an approved operation tool; it does not generate SQL.
4. **Coordinator** — validates evidence and creates a bounded context for the OpenAI chat model.
5. **Response Validator** — validates source/evidence scope again before returning the answer and citations.

Conditional edges send policy requests to retrieval, data requests to an approved data operation, mixed requests through both, and denied/unsupported requests to a safe response path. `src/hr_assistant/tools.py` currently defines 14 LangChain tools; the exact names and schemas are described in the [file guide](docs/project_file_guide.md). Repository authorization remains authoritative even when a tool is selected.

## MCP integration

`src/hr_assistant/mcp_server.py` exposes two read-only tools over stdio: `own_leave_balance` and `own_latest_payslip`. `src/hr_assistant/mcp/client.py` starts the server as an on-demand subprocess, initializes a session, discovers tools, and calls a named tool with a server-resolved `Identity`. The server is intentionally not a long-running HTTP service or persistent Docker Compose service.

For local demonstration only, the subprocess uses `MCP_DEMO_USERNAME` as its process identity. This is not production principal propagation. Do not treat MCP production identity or full API/graph/MCP parity as complete; see [MCP notes](docs/mcp_tools.md).

## LangSmith status

Optional LangSmith environment settings and initialization exist. **End-to-end tracing has not yet been completed and verified.** Trace inspection, node-level tracing validation, evaluations, and production monitoring are pending. LangSmith is not part of the authorization decision path.

## Local setup

### Prerequisites

- Python 3.11 recommended (the Docker image uses Python 3.11; `pyproject.toml` accepts Python 3.10–3.12).
- `uv` for the locked local dependency install.
- Docker Desktop and the Compose plugin if using containers.
- An OpenAI API key for chat and embeddings. The key stays in your local `.env`; never commit or paste it into source files.

### Local Python execution

From the repository root:

```powershell
Copy-Item .env.example .env   # only if .env does not already exist
# Edit .env locally and set OPENAI_API_KEY. Keep the value private.
uv sync --frozen
uv run uvicorn hr_assistant.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
uv run streamlit run src/hr_assistant/frontend.py --server.address 127.0.0.1 --server.port 8501
```

Open the frontend at [http://localhost:8501](http://localhost:8501). The API health route is [http://localhost:8000/health](http://localhost:8000/health); the interactive API schema is at [http://localhost:8000/docs](http://localhost:8000/docs).

On Windows, Chroma's native dependency may require Microsoft C++ Build Tools (MSVC 14+). The Linux container includes build tools, but its image has not been rebuilt and verified in the current recorded validation.

### Docker Compose local execution

```powershell
Copy-Item .env.example .env   # only if .env does not already exist
# Set OPENAI_API_KEY in .env, then:
docker compose config --quiet
docker compose up --build
```

Compose defines only `api` and `frontend`, publishes them on `127.0.0.1:8000` and `127.0.0.1:8501`, and mounts `./data` into the API container. Stop the foreground stack with `Ctrl+C`, or use `docker compose down` (never add `-v` if you need to retain data). The ports and configuration have been validated; Docker engine access/build, health checks, actual container startup, and restart persistence are **not verified** in the latest recorded project validation.

### Environment variables

See [.env.example](.env.example) for names and safe blank placeholders. Important values include `OPENAI_API_KEY`, `OPENAI_CHAT_MODEL`, `OPENAI_EMBEDDING_MODEL`, `DATABASE_PATH`, `HANDBOOK_PDF_PATH`, `VECTORSTORE_PATH`, `DEMO_AUTH_ENABLED`, OIDC issuer/audience/JWKS settings, and optional `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, and `LANGCHAIN_PROJECT`. Demo authentication is for local use only. Do not put secrets in a committed file.

## Testing and validation

Useful commands from the repository root:

```powershell
uv run pytest -q
uv run pytest tests/security/test_frontend_navigation.py -q
uv run python scripts/validate_db.py data/database/deccan_hr.sqlite
uv run python -m py_compile src/hr_assistant/main.py src/hr_assistant/frontend.py src/hr_assistant/agents/graph.py src/hr_assistant/agents/workflow_security.py src/hr_assistant/database/repository.py src/hr_assistant/tools.py
uv lock --check
uv pip check --python .venv\Scripts\python.exe
docker compose config --quiet
```

API tests write audit events unless the test process disables the repository audit method; use a disposable database or the test command recorded in [testing notes](docs/testing.md) when preservation of the supplied data matters. The optional live retrieval test requires `RUN_LIVE_RAG_TESTS=1`, a working OpenAI connection/key, and the existing local Chroma store.

Historical results supplied in the project handoff: the frontend navigation suite reported **15 passed**, and a focused security/graph run reported **100 passed**. These were not rerun during this documentation task; the 100-pass count is not present in the dated logs available in this checkout. `BUILD_PROGRESS.md` contains other dated suite results (including an offline run with one gated live test skipped); compare dates and commands rather than combining counts. The live Docker image and LangSmith traces remain unverified.

## Limitations and next steps

### Implemented

- Local role-aware UI, FastAPI identity routes, read-only operations, deterministic repository checks, 14 LangChain tools, five-node LangGraph workflow, page-aware handbook RAG, local SQLite/Chroma storage, stdio MCP tools, tests, and local Compose configuration.

### Pending verification or configuration

- Docker image build, container health/runtime, and data persistence after container restart.
- Live OIDC identity provider and production-grade MCP principal propagation.
- End-to-end LangSmith trace inspection and evaluation workflow.
- Broader live model-backed and UI/browser verification beyond the historical runs recorded in `BUILD_PROGRESS.md`.

### Deliberately unavailable or constrained

- Cross-employee PAYROLL_ADMIN payslip access without a trusted assignment source.
- Department headcount (view exists, but no `access_rules` entry).
- POSH and medical/EAP records (not present in the supplied database); disciplinary/case-owner access where ownership cannot be established.
- Employee training/performance and Manager performance operations.
- Payroll summary/component/processing-status report operations.
- Cloud deployment; this project is local-only and SQLite/Chroma are single-replica local stores.

## Project documentation

- [Architecture walkthrough](docs/architecture.md)
- [Editable Mermaid architecture](docs/architecture.mmd)
- [File-by-file project guide](docs/project_file_guide.md)
- [Interview preparation](docs/interview_preparation.md)
- [Engineering challenges and decisions](docs/project_challenges.md)
- [Testing and validation notes](docs/testing.md)
- [Authentication](docs/authentication.md) · [access-control matrix](docs/access_control_matrix.md) · [security remediation](docs/security_remediation.md)
- [Frontend navigation](docs/frontend_navigation.md) · [MCP tools](docs/mcp_tools.md) · [RAG rebuild/rollback](docs/rag_rebuild.md)
