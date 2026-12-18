# Architecture and request flow

The detailed editable architecture is in [architecture.mmd](architecture.mmd). GitHub renders Mermaid in Markdown, and the README contains a compact embedded view. This page explains the real request paths and their security boundaries.

## Application components

| Area | Implementation |
|---|---|
| User interface | Streamlit in `src/hr_assistant/frontend.py`; all business data calls go through FastAPI. |
| HTTP/API | FastAPI routes in `src/hr_assistant/main.py`; the API resolves each request to a server-side `Identity`. |
| Authorization/data | `Authorizer` reads SQLite `access_rules`; `HRRepository` enforces operation-specific identity, scope, direct-report, and fixed-projection checks before SQL. |
| AI orchestration | Five-node LangGraph in `src/hr_assistant/agents/graph.py`; it uses deterministic preflight, specialist nodes, a coordinator, and a final validator. |
| Tools | Fourteen LangChain tools in `src/hr_assistant/tools.py`; they call the repository or tier-filtered RAG functions. Tools do not expose arbitrary SQL. |
| Handbook retrieval | PyMuPDF parser, OpenAI embeddings, and persistent Chroma with policy/page/tier metadata. The retriever derives role tiers before semantic or exact lookup. |
| MCP | A Python MCP stdio client starts a local FastMCP subprocess on demand. The server offers two own-record tools and reuses `HRRepository`. It is not a persistent Compose service. |
| Observability | Structured local logs and optional LangSmith configuration. End-to-end tracing has not been verified. |

## Request sequences

### Dedicated page request

1. Streamlit sends the existing demo token or bearer credential to a FastAPI route.
2. `identity()` validates the credential path and maps the username/subject to active `users_roles`; role and employee ID are never accepted from a page query parameter.
3. The endpoint calls the corresponding repository method (for example `own_profile`, `leave_balances`, or `latest_payslip`).
4. The repository checks the current access rule and applies a fixed query/projection. Personal endpoints pass the authenticated employee ID.
5. FastAPI returns only the result allowed by that operation. Audit events use a separate audit write connection.

### Chat request

1. `/chat` resolves the identity and creates the graph with that trusted identity.
2. **Classifier** performs deterministic request/target checks before tool construction, protected retrieval, or model use. It selects `policy`, `data`, `mixed`, `denied`, `unsupported`, or safe acknowledgement behavior.
3. **Policy Researcher** invokes `handbook_search` or `policy_id_lookup`. Those functions query SQLite-derived allowed tiers before accessing Chroma.
4. **Data Analyst** invokes only the supported LangChain tool selected by application routing. Each tool calls a repository method, which rechecks access before parameterized SQL.
5. **Coordinator** calls `validate_evidence_before_llm` before assembling source content and data for the chat model. The authorization scope supplied in context is generated server-side from validated source metadata; it cannot grant access.
6. **Response Validator** validates the evidence/source scope again before the API returns an answer and structured citations.

Mixed questions pass through both the policy researcher and data analyst before coordination. Denied and unsupported requests take a safe response path; they do not receive fabricated evidence.

## Storage and retrieval

SQLite contains demo identity mappings, HR sample records, the authoritative access rules, and handbook policy metadata. `connect()` defaults to read-only mode. Audit writing is a separate operation. Chroma stores PDF-derived chunks and embeddings under `data/vectorstore/chroma`; `store_lifecycle.py` resolves the active collection through a manifest. Rebuild staging, backup, promotion, and rollback are documented in [rag_rebuild.md](rag_rebuild.md).

For handbook queries, the server derives authorized tiers from the authenticated role and `access_rules`, then applies that tier restriction before Chroma retrieval. Exact policy lookup first validates the policy's tier in SQLite. Chunks carry document title/version, chapter/section, policy ID, PDF page, printed page, source filename, and access tier.

## MCP lifecycle

`list_tools()` and `call_tool()` in `src/hr_assistant/mcp/client.py` create an on-demand stdio subprocess, initialize an MCP session, and perform discovery/invocation. The current local demo principal is passed in process environment as `MCP_DEMO_USERNAME`; production-grade principal propagation is not implemented. MCP is a separate client/server path, not a continuously running API or Compose service, and full MCP/API/graph parity is not claimed.

## External AI and observability

The configured OpenAI chat model is used by the coordinator; `text-embedding-3-small` is the configured embedding model. The model receives only evidence that has passed server-side validation. LangSmith tracing variables and conditional environment setup exist, but no end-to-end trace inspection, node trace validation, evaluation, or monitoring result is claimed.

## Local container topology

Docker Compose defines only `api` and `frontend`; both published ports bind to loopback (`127.0.0.1:8000` and `127.0.0.1:8501`). Uvicorn and Streamlit listen on `0.0.0.0` inside their containers. Compose mounts `./data` for persistence. The MCP stdio process is launched only by its client. Compose configuration validation is recorded as passed; image build, service startup, health check behavior, and restart persistence remain unverified in the latest recorded results. SQLite and Chroma are local single-replica stores, not shared multi-replica services.
