# Interview preparation guide

This guide is written for explaining the implementation accurately as a fresher presenting a substantial portfolio project. Use the limits in each answer: the local demo is not a production HR deployment, Docker runtime is not verified in the latest record, and LangSmith trace inspection is pending.

## 1. Project introduction

### 30-second introduction

“I built a local HR assistant that combines structured employee data with handbook search. The UI is in Streamlit, the API is FastAPI, and a five-node LangGraph workflow routes policy and HR-data questions to bounded tools. The important design choice is that authorization comes from a server-resolved identity and SQLite access rules before a tool, query, retrieval, or model context is used. The included records are synthetic, and I have tests around Employee, Manager, HR Admin, and Payroll Admin boundaries.”

### One-minute explanation

“The project addresses two common HR information needs: employees need quick policy answers, and users need access to role-appropriate records such as their own leave or payslip. A Streamlit workspace calls a FastAPI backend. FastAPI maps a local demo username—or, when configured, a validated bearer subject—to an identity stored in SQLite. The graph has a classifier, policy researcher, data analyst, coordinator, and response validator. Handbook content is parsed from a PDF, embedded with the configured OpenAI embedding model, and stored in local Chroma. Structured HR records stay in SQLite and are read through a parameterized repository. Access checks are deterministic; the LLM summarizes already-authorized evidence and cannot make the authorization decision. MCP is a separate on-demand stdio demonstration with two own-record tools. LangSmith is configured but end-to-end traces have not been verified.”

### Three-minute explanation

“I started from a synthetic HR database that includes users and roles, employees and reporting lines, leave, payroll, training, performance, handbook metadata, and an `access_rules` table. The access rules are the source for row scope and allowed columns. I kept the Streamlit frontend thin: it calls FastAPI and renders the result rather than querying SQLite itself.

“At the API boundary, the server resolves the demo identity from active `users_roles`, or can validate a configured OIDC/JWT and map its subject back to that table. The chat request passes that trusted `Identity` to LangGraph. The classifier applies deterministic target checks first. For policy questions, the policy researcher calls either semantic search or exact policy lookup. The retriever derives allowed handbook tiers from SQLite and applies the tier filter before Chroma access. For data questions, the data analyst calls an approved LangChain tool. The repository independently checks the role, table scope, employee target, and fixed projection before parameterized SQL.

“For a mixed question, the graph retrieves policy and data evidence before the coordinator. The coordinator validates the evidence and scope before sending it to the OpenAI chat model. A final response-validator node checks the source scope again. The model is responsible for explaining the provided evidence, not for deciding whether the user is authorized.

“A few examples show why these boundaries matter: Managers are resolved to direct reports through `employees.manager_id`; PAYROLL_ADMIN cannot use an `all` rule as proof that a particular employee is assigned to them; an Employee’s ‘my profile’ language binds to the authenticated ID; and negated phrases like ‘do not access another employee’ must not be mistaken for a positive foreign request. These behaviors have regression tests. The app is local-only, uses synthetic data, and still has limits: live OIDC and production MCP identity are not configured, Docker runtime is unverified, and LangSmith traces have not been inspected.”

### Five-minute architecture walkthrough

1. **Start at the user and UI.** The four roles see different navigation in `frontend.py`. A page action calls FastAPI; Streamlit does not decide the data permission.
2. **Show the identity boundary.** `main.py:identity()` resolves active local demo users or validates the configured JWT path. The resulting role/employee ID comes from SQLite and is packed into `Identity`.
3. **Show authorization before operations.** `workflow_security.py` performs graph preflight. `Authorizer` reads `access_rules`. `HRRepository` rechecks scope at the data boundary. The check is independent of what the model says.
4. **Walk through the five graph nodes.** Classifier, Policy Researcher, Data Analyst, Coordinator, Response Validator. Policy-only requests skip data; data-only requests skip retrieval; mixed questions use both specialists. Denied/unsupported requests do not proceed through protected tools.
5. **Explain the two kinds of evidence.** SQLite contains structured records and permissions. Chroma contains handbook chunks, including title/version, chapter/section, policy, page, and access tier. The retriever filters by tier before searching.
6. **Show the tool boundary.** LangChain tools have named schemas and delegate to shared repository/RAG methods. They are not general SQL execution. MCP is separate: its client launches a stdio server on demand and discovers two own-record tools.
7. **Close with validation and limits.** Evidence is checked before the coordinator and again before response return. Explain historical tests only with their command/date, and state that Docker runtime, production identity propagation, and LangSmith tracing remain unverified.

## 2. End-to-end implementation explanation

### Frontend and backend

Streamlit holds the local session token and selected page, renders the role-aware shell, and sends HTTP requests using `requests`. FastAPI defines request models such as `Login` and `Chat`, resolves identity for routes, and connects the UI to repository/graph operations. The API uses synchronous handlers and synchronous repository/model calls in the current code; do not describe it as an async architecture.

### Authentication and authorization

Local demo authentication maps a username to an active `users_roles` row. The optional bearer path verifies JWT signature, required claims, issuer, audience, expiry, and subject mapping. Authentication answers “who is this?”; authorization answers “may this identity perform this operation on this target?” Authorization checks use database rules plus operation-specific conditions such as direct-report relationships and Payroll Admin assignment safeguards.

### LangGraph and LangChain

LangGraph holds question, trusted identity, category, evidence, records, source citations, and safe error state. Conditional edges route policy, data, mixed, denied, unsupported, and acknowledgement categories. The graph lazily builds a tool cache after preflight. LangChain tools package narrowly named operations; the repository/RAG functions remain the enforcement points. The coordinator receives validated evidence and server-generated scope, and the final graph node validates it again.

### RAG and Chroma

The ingestion code parses text page-by-page with PyMuPDF and joins it to SQLite policy metadata. It separates known policy boundaries and assigns each chunk a tier, chapter, policy and page metadata. Chunk text is split in overlapping windows (up to 1,800 characters with a 1,500-character step). OpenAI embeddings map text to vectors; persistent Chroma stores vectors, text, and metadata. Semantic search filters the allowed tiers; exact policy search checks SQLite metadata before vector retrieval. Rebuild staging prevents the active collection from changing until validation passes and retains rollback collections.

### SQLite

SQLite stores the synthetic employee data, identity mappings, `access_rules`, and handbook metadata. `connect()` is read-only by default. Repository SQL uses fixed selections and parameters. A separate audit operation writes audit decisions; never infer that the whole application is strictly read-only when audit logging exists.

### MCP

`mcp.client` uses the MCP Python SDK stdio client to start `mcp_server.py`, initialize the session, list tools, and call a tool. The two tools use the same repository authorization. The local process identity uses `MCP_DEMO_USERNAME`; this is a demo mechanism, not production delegated identity. MCP is not part of Compose startup and is not an HTTP server.

### OpenAI, LangSmith, and Docker

OpenAI provides the configured chat and embedding model integrations. No key is hardcoded; it is read from environment settings. LangSmith environment/configuration hooks exist, but end-to-end tracing has not been verified. Docker Compose has API and frontend services, loopback-published host ports, internal container listeners, and a `./data` mount. Configuration has been validated; image build/runtime and persistent restart behavior remain unverified.

## 3. File-level interview priorities

| File | What to explain and defend |
|---|---|
| `src/hr_assistant/main.py` | The API boundary, server-side identity resolution, and why client-supplied roles/employee IDs are not trusted. |
| `src/hr_assistant/security/identity.py` | Why the authenticated principal is represented as a server-created immutable object and carries manager relationships. |
| `src/hr_assistant/security/authorization.py` | How actual `access_rules` and role-derived handbook tiers drive permission checks. |
| `src/hr_assistant/database/repository.py` | Parameterized SQL, fixed projections, row scope, and fail-closed PAYROLL_ADMIN behavior. |
| `src/hr_assistant/agents/graph.py` | The five nodes, routing, lazy tools, evidence flow, and source construction. |
| `src/hr_assistant/agents/workflow_security.py` | Deterministic target detection, self-reference/negation handling, and pre-LLM evidence checks. |
| `src/hr_assistant/tools.py` | Bounded tool schemas and delegation to shared authorized operations. |
| `src/hr_assistant/rag/ingestion.py` | Page-aware chapter/policy metadata, chunk boundaries, and access-tier assignment. |
| `src/hr_assistant/rag/retriever.py` | Loading the active collection and filtering tiers before semantic/exact retrieval. |
| `src/hr_assistant/rag/store_lifecycle.py` and `rebuild.py` | Why rebuild is staged, backup verified, manifest switched atomically, and rollback retained. |
| `src/hr_assistant/mcp/client.py` and `mcp_server.py` | On-demand stdio lifecycle, discovery, tool scope, and production identity gap. |
| `src/hr_assistant/frontend.py` | Streamlit navigation, callbacks, API-only data flow, and rendered source citations. |
| `tests/security/` | How role-specific failures and positive paths are regression tested. |

Be ready to explain why every boundary exists and what tests prove it. Avoid memorizing code without understanding the request and evidence flow.

## 4. Technical questions and interview answers

Each answer gives a definition, intuition, project example, and a likely follow-up.

### Python and backend

#### 1. What is FastAPI, and why use it here?

**Answer:** FastAPI is a Python framework for declaring HTTP routes, parsing/validating request data, and producing API documentation. I use it as the backend boundary between Streamlit and protected application operations. `/chat` validates a `Chat` request and resolves the server identity before creating the graph. **Example:** the profile route gets identity from the demo token or bearer credential, then calls `own_profile`. **Follow-up:** Which routes are asynchronous? In this implementation, the handlers are synchronous.

#### 2. What is Pydantic doing in the API?

**Answer:** Pydantic validates and structures Python data using declared models. Here `Login` and `Chat` are Pydantic request models, so the API receives a username or question in a defined shape. **Intuition:** it catches malformed input at the boundary. **Example:** the UI posts `{"question": "..."}` to `/chat`. **Follow-up:** Does validation authorize the target? No; identity and access checks are separate.

#### 3. What is the difference between authentication and authorization?

**Answer:** Authentication establishes who the requester is; authorization decides which operation/data that identity can access. **Project example:** `/auth/demo` maps a username to an active database user, while `Authorizer.require()` and repository methods check table scope and employee target. **Follow-up:** Why not put both in the model prompt? Because natural-language generation is not a security boundary.

#### 4. Why parameterized SQL?

**Answer:** Parameterized SQL sends values separately from SQL structure, which prevents values from changing the query's meaning and supports safe query reuse. **Project example:** employee IDs, policy IDs, and names are query parameters; table projections and operation SQL are application-defined. **Follow-up:** Can a parameter stand in for a column name? No; structural SQL choices must be fixed or explicitly allowlisted.

#### 5. How does error handling work?

**Answer:** The API maps invalid identity and denied access to HTTP errors; frontend helpers show generic messages; the graph returns safe unavailable/denied responses instead of raw tracebacks or record values. **Example:** a 401 clears the local session; a failed model call gets a generic grounded-response failure. **Follow-up:** What should logs contain? Correlation/operation and exception category where appropriate, but not credentials or HR record values.

#### 6. Does the app use async execution?

**Answer:** The API routes and graph nodes shown in the current implementation are synchronous. The MCP client API uses async context management because the MCP stdio session is asynchronous. **Example:** `connect_mcp()` is an async context manager. **Follow-up:** How might you scale concurrent model calls? Introduce async execution carefully and test timeouts/resource bounds without changing authorization order.

### Agentic AI and orchestration

#### 7. What is an AI agent in this project?

**Answer:** Here, “agentic” means a controlled workflow where a model-backed system can route a request through defined steps and call bounded tools. It is not an autonomous process with unrestricted access. **Example:** the graph chooses policy retrieval or an approved HR operation. **Follow-up:** What constrains it? Deterministic preflight, typed tools, repository authorization, and evidence validation.

#### 8. Why LangGraph instead of a simple chatbot chain?

**Answer:** LangGraph makes the workflow state and conditional routing explicit. That is useful when policy-only, data-only, mixed, denied, and unsupported requests must follow different paths. **Example:** mixed questions retrieve handbook evidence and then obtain database evidence before coordination. **Follow-up:** Could a simple chain work? For a single prompt/response it could; explicit graph routing is clearer for this multi-path flow.

#### 9. Why five nodes?

**Answer:** The five nodes separate responsibilities: Classifier, Policy Researcher, Data Analyst, Coordinator, and Response Validator. **Intuition:** routing, evidence acquisition, response generation, and final checks should be inspectable separately. **Example:** the classifier can deny before constructing tools; the validator checks citations/evidence after generation. **Follow-up:** Is every node always run? No; conditional edges skip specialist nodes when they are not needed.

#### 10. What is graph state?

**Answer:** State is the data carried between graph steps. This graph state includes the question, trusted identity, category, evidence, records, answer, sources, and errors. **Example:** the Policy Researcher adds handbook evidence and structured metadata to state. **Follow-up:** Is model-generated role stored as authority? No; the identity in state comes from the API.

#### 11. How are tools invoked?

**Answer:** `tools.py` defines LangChain `@tool` functions with bounded schemas. The graph selects a named tool and invokes it with fixed or resolved arguments. The tool delegates to an authorized repository/retrieval method. **Example:** exact policy lookup takes a policy ID and checks the user's tier before Chroma access. **Follow-up:** Can the model send arbitrary SQL? No SQL-execution tool exists.

#### 12. Why not use one generic tool for every request?

**Answer:** Named tools make operation scope and inputs explicit, and each maps to code that can enforce a specific permission and projection. **Example:** `manager_direct_report_directory` has no manager ID argument; it uses authenticated identity. **Follow-up:** Does a narrow schema alone prove safe access? No, repository authorization still checks.

#### 13. How do you prevent prompt injection from changing permissions?

**Answer:** Authorization does not depend on the model. The app performs deterministic checks before protected tools/retrieval and rechecks at repository boundaries. Retrieved text is treated as untrusted content, and the coordinator is told to answer only from validated evidence. **Example:** foreign Employee targets are denied before tool construction in covered graph tests. **Follow-up:** Does this eliminate prompt injection? No; prompt injection remains a risk to evaluate, but it cannot grant a database scope through the implemented authorization code.

### RAG and vector retrieval

#### 14. What is RAG?

**Answer:** Retrieval-Augmented Generation finds relevant source material at question time and supplies it to a language model to ground an answer. **Project example:** handbook chunks are retrieved from Chroma and passed to the coordinator with metadata. **Follow-up:** Why not train the policy into the model? Policy changes are easier to reflect by rebuilding/indexing sources than fine-tuning model weights.

#### 15. Why use RAG instead of fine-tuning?

**Answer:** RAG keeps the handbook as an external source, lets answers cite sections/pages, and makes policy updates a data/index change. Fine-tuning is not a reliable way to store exact current policy details. **Example:** exact policy lookup can return a section ID and page metadata. **Follow-up:** What can still go wrong? Bad parsing, chunk boundaries, retrieval misses, stale indexing, or unsupported claims.

#### 16. What is an embedding?

**Answer:** An embedding is a numeric vector representing semantic features of text so similar meanings can be compared geometrically. **Project example:** configured OpenAI embeddings are stored alongside handbook text in Chroma. **Follow-up:** Does semantic similarity prove a policy is applicable? No; metadata, authorization, source validation, and answer reasoning are also needed.

#### 17. What is a vector database doing here?

**Answer:** Chroma stores handbook text, embeddings, and metadata and supports similarity retrieval with filters. **Intuition:** it helps find relevant wording even when a user does not repeat the exact policy terms. **Example:** the retriever applies the authorized access-tier filter to a semantic query. **Follow-up:** Where is structured HR data stored? In SQLite, not the vector store.

#### 18. How are chunks created?

**Answer:** PyMuPDF extracts each PDF page. The parser uses known SQLite chapter/section metadata and known policy IDs, assigns chapter/tier/page metadata, splits at policy boundaries, then chunks text in overlapping windows. **Example:** parser tests assert 203 policy IDs and distinguish PDF page from printed page. **Follow-up:** Why overlap? To reduce loss of context at a chunk edge; overlap is not a substitute for semantic chunk evaluation.

#### 19. Semantic versus exact retrieval?

**Answer:** Semantic search ranks chunks by vector similarity; exact lookup selects a known policy ID. **Project example:** `search()` does vector similarity with a tier filter, while `lookup_policy()` checks the policy ID and access tier in SQLite before querying Chroma metadata. **Follow-up:** Which should be used for a known ID? Exact lookup avoids relying on approximate similarity.

#### 20. How do you handle retrieval quality?

**Answer:** The parser has regression checks for metadata, the live retrieval test checks an Employee annual-leave query against the persistent store when enabled, and rebuild validation verifies chunk contents and metadata before promotion. **Example:** page 22's Chapter 07 metadata has a dedicated regression. **Follow-up:** Is there a full retrieval evaluation set? Not a completed broad benchmark in the current documentation; that remains future work.

#### 21. How is retrieval access-controlled?

**Answer:** The retriever asks `Authorizer.handbook_tiers()` for permitted tiers from database rules and the role tier before Chroma access. Exact lookup also confirms the policy's tier in SQLite. Evidence is validated again before the model. **Follow-up:** Why filter before retrieval, not just after? To avoid retrieving restricted content into application/model context at all.

### LangChain and MCP

#### 22. What is a LangChain tool?

**Answer:** A tool wraps a function with a name, description, and input schema that an application/model workflow can invoke. **Project example:** `own_profile` has no caller-selected employee ID; it closes over authenticated identity. **Follow-up:** Is a tool description a security rule? No, code in the repository must enforce authorization.

#### 23. What is MCP?

**Answer:** Model Context Protocol is a client/server protocol for discovering and invoking tools or resources through a common interface. **Project example:** the MCP client initializes a session over stdio and discovers two own-record tools. **Follow-up:** Is the server an HTTP service? No, the implementation is stdio and is launched on demand.

#### 24. How is MCP different from directly calling a Python function?

**Answer:** MCP adds a protocol boundary and standard discovery/invocation format so clients can interact with tool servers. **Example:** `list_tools()` discovers the server's tool schemas before `call_tool()`. **Follow-up:** What is the current identity limitation? Local demo principal is passed through process configuration; production-grade principal propagation is pending.

### LangSmith

#### 25. What is LangSmith and how would it help?

**Answer:** LangSmith is an observability/evaluation service for LangChain workflows. Traces can show model/tool steps, timing, and failures. **Project status:** configuration hooks exist, but end-to-end tracing and trace inspection are unverified. **Follow-up:** How would you verify it? Run a synthetic request with tracing enabled, confirm each expected node/tool span, check for secret/PII leakage, then inspect errors/metadata and document the trace ID without exposing the answer or records.

#### 26. What is the difference between configured tracing and verified tracing?

**Answer:** Configuration means the application can receive tracing settings. Verification means a real run emitted a trace and someone confirmed the expected spans and safe fields. **Project example:** only the former is currently claimed. **Follow-up:** What would you not claim today? Successful node-level tracing, evaluations, or production monitoring.

### Databases and security

#### 27. Why use SQLite and Chroma together?

**Answer:** They solve different access patterns. SQLite is suited for exact, relational HR records and access rules; Chroma is suited for semantic similarity over handbook text. **Example:** leave balance queries use SQL; “what is the annual leave policy?” uses handbook retrieval. **Follow-up:** Can Chroma authorize the caller? No, policy/access metadata comes from SQLite and server logic.

#### 28. How do you enforce role-based access control?

**Answer:** The backend resolves role from `users_roles`, looks up operation/table rules in `access_rules`, checks target scope, and returns fixed columns through repository methods. **Example:** Manager direct reports are selected using the authenticated Manager's ID in `employees.manager_id`. **Follow-up:** What if a rule is missing? The operation fails closed.

#### 29. What is the difference between row and column authorization?

**Answer:** Row scope controls which employee records may be accessed; column scope controls which attributes may be returned. **Project example:** directory and own profile paths use explicit safe projections; Manager directory returns only ID, name, department, designation. **Follow-up:** Why not select `*` and filter later? Unapproved fields could cross the data boundary or enter logs/model context.

#### 30. Why should an LLM not execute arbitrary SQL?

**Answer:** Generated SQL is difficult to constrain safely, can access unintended tables/columns, and may be manipulated by prompt injection. **Project example:** no SQL tool is exposed; named repository methods use parameters and projections. **Follow-up:** How do you support a new query? Add a reviewed operation with explicit scope and tests.

#### 31. What does fail-closed mean here?

**Answer:** If identity, rule, target relationship, or evidence scope cannot be established, the operation is denied or returns a safe unavailable response. **Example:** PAYROLL_ADMIN cannot retrieve another employee's payslip until an assignment source exists. **Follow-up:** How do you avoid false positives? Use clause-aware deterministic parsing with regression cases while retaining repository checks.

#### 32. Why is `payroll=all` not enough for cross-employee access?

**Answer:** It expresses a table-level role scope, but the application still requires a trusted operation-specific assignment source to establish which employees the Payroll Admin is assigned to. The current schema has no such mapping. **Example:** own payslip works; foreign target is rejected before the payroll query. **Follow-up:** What data model would you propose? A reviewed, audited payroll assignment relation with validity and ownership semantics—not a chat-supplied list.

### Deployment and testing

#### 33. What does Docker Compose run?

**Answer:** The local Compose file defines an API container and a Streamlit frontend container. Both host ports bind to loopback; the containers listen on their internal interfaces, and the API mounts local `data/` for SQLite/Chroma persistence. **Follow-up:** Is MCP a third service? No; stdio MCP is an on-demand subprocess.

#### 34. Has the Docker image been verified?

**Answer:** Compose configuration was validated, but the recorded build/runtime attempt was blocked by Docker Desktop engine access. So I can explain the intended configuration but should not claim container startup, health-check behavior, or restart persistence as verified. **Follow-up:** What is next? Obtain working engine access, build, inspect health, test service communication, restart without deleting volumes, and verify data persists.

#### 35. What kinds of tests exist?

**Answer:** The suite includes unit-style authorization/repository checks, FastAPI `TestClient` identity/read tests, graph tests with mocked model/tool behavior, AppTest navigation/render checks, parser/RAG lifecycle tests, and an actual stdio MCP subprocess test. A live retrieval test is gated. **Follow-up:** What are mocks unable to prove? They cannot prove external API, running container, live trace, or real network behavior.

#### 36. Why test four roles separately?

**Answer:** A feature that works for one role can leak or incorrectly deny data for another. Role-by-role cases make the permission matrix explicit and test both positive and negative paths. **Example:** Manager direct report leave should work while team payroll is denied. **Follow-up:** What about sensitive data with no source table? State it is unsupported/unverified rather than inventing permission or records.

## 5. Project defense questions

### Why did you choose LangGraph?

The request can be policy-only, data-only, mixed, denied, or unsupported. LangGraph represents those states and conditional transitions explicitly. A simple chain would be shorter for one path but less clear for this controlled workflow.

### Why both SQLite and Chroma?

SQLite holds relational business data and source permissions; Chroma makes semantic handbook retrieval practical. They are not interchangeable, and Chroma is not treated as an authorization database.

### How do you stop the LLM bypassing permissions?

The LLM never decides authorization. The API supplies trusted identity, graph preflight runs before tools, repository/retriever check at their own boundaries, and evidence is checked before it reaches the coordinator. Tools expose approved operations rather than arbitrary SQL.

### What happens when retrieval fails?

The retrieval path returns a safe unavailable/empty evidence outcome. The assistant should not fabricate a policy answer or citation; the coordinator only runs when evidence is present and validated. Live failure behavior should still be evaluated against the configured OpenAI/Chroma environment.

### How are different HR roles handled?

Role and employee ID are resolved from active database identity mappings. Each operation checks `access_rules` and applies specific limits: self access, actual direct reports, HR Admin fixed reports, and PAYROLL_ADMIN own payslip absent assignments. Handbook tiers also differ by role.

### Why use MCP?

It demonstrates standardized tool discovery/invocation over a local stdio client/server boundary. The current tools are intentionally small and read-only. The production identity path is a known limitation.

### What are the main limitations?

Local demo auth is not production authentication; no live OIDC provider is configured; MCP uses demo process identity; LangSmith traces have not been verified; Docker runtime is unverified; SQLite/Chroma are single-replica local stores; certain HR datasets/operations (POSH, medical/EAP, case-owner mapping, headcount, some role reports) are absent or unsupported.

### What would you improve next?

1. Verify Docker build/startup/health/restart persistence in a working Docker environment.
2. Configure and test an identity provider and production-safe MCP principal delegation.
3. Verify LangSmith traces and establish privacy-safe workflow evaluations.
4. Build a representative retrieval/answer evaluation dataset with citation-support checks.
5. Add any additional HR operation only after its data source, access rule, fixed projection, and tests are approved.

### How would you scale it?

First replace local single-replica SQLite/Chroma with appropriately managed shared stores and identity services, then add bounded concurrency, operational metrics, backup/restore, secret management, and deployment controls. Preserve the same identity, access-check, and evidence-validation boundaries. This is a design discussion, not a claim that the current app is horizontally scalable.

### How would you evaluate response quality?

Use a curated set of policy and structured-data questions, measure retrieval relevance, verify citations against source chunks, evaluate answer support/abstention, and run role/negative tests to ensure unauthorized evidence never reaches tools or model context. Keep authorization tests separate from answer-quality scores.

### How would you verify LangSmith tracing?

Use synthetic questions and identities, enable the existing tracing settings, run policy/data/mixed and denied cases, inspect expected node/tool spans, and review trace inputs/outputs for secrets or HR values. Record what was observed. Until that procedure is run, say tracing is configured but unverified.

## 6. Architecture walkthrough while presenting the diagram

1. Start with the four user roles and the Streamlit workspace.
2. Follow the HTTP request to FastAPI and show the demo/OIDC identity resolution branches.
3. Point to `access_rules`, direct-report relationship checks, and fixed repository projections.
4. Follow chat into the Classifier; show the two specialist routes and the mixed-question route.
5. For policy, trace parser-produced metadata to the tier filter and persistent Chroma. For HR data, trace the tool to parameterized SQLite access.
6. Show evidence validation before coordinator context and again at final response validation.
7. Describe MCP separately as an on-demand stdio subprocess path; it is not a persistent service or a proven graph path.
8. Point to LangSmith as configured but unverified, and distinguish that status from the application execution path.

## 7. Revision checklist

### Concepts to understand

- Authentication vs authorization; row scope vs column projection.
- LangGraph nodes, state, conditional routing, and bounded tool calls.
- RAG, embeddings, chunking, semantic search, exact lookup, and metadata filters.
- SQLite parameterization and Chroma persistence/collection lifecycle.
- MCP stdio lifecycle and the difference between local demo identity and production delegation.
- Evidence-grounded answers, citation verification, and safe abstention.

### Files to know

- `main.py`, `identity.py`, `authorization.py`, `repository.py`.
- `agents/graph.py`, `agents/workflow_security.py`, `tools.py`.
- `rag/ingestion.py`, `rag/retriever.py`, `rag/rebuild.py`, `rag/store_lifecycle.py`.
- `mcp/client.py`, `mcp_server.py`, `frontend.py`.
- The relevant four-role tests and `docker-compose.yml`.

### Workflows to demonstrate

- Employee handbook query with a source reference.
- Employee own profile/leave/payslip.
- Manager own record versus permitted direct-report operation.
- HR Admin supported training/performance operation and unsupported headcount boundary.
- Payroll Admin own payslip and foreign-payslip denial.
- MCP discovery and own-record tool call using a synthetic identity.

### Practice before interviews

- Explain each security denial without suggesting the model made it.
- Identify which behaviors were tested and which remain unverified.
- Give one bug-fix story from negation/self-reference, one metadata/RAG story, and one frontend/dependency story.
- State clearly that no real employee information is used and avoid revealing secrets or record values during a demo.
