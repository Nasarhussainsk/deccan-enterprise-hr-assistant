# MCP tools

The server uses Python MCP SDK FastMCP over stdio. Tools are read-only and call the same authorization-aware HRRepository as the API.

| Tool | Inputs | Output | Access |
|---|---|---|---|
| `own_leave_balance` | none | authenticated principal's own leave balances only | `access_rules.leave_balances`; target is explicitly set to the principal's employee ID |
| `own_latest_payslip` | none | permitted latest payslip summary | `access_rules.payroll` |

The MCP principal is passed in process configuration by backend code (`MCP_DEMO_USERNAME` for local demo only), never accepted as a tool argument. Use `hr_assistant.mcp.client` to initialize and discover tools or call a named tool. Production requires an authenticated service-to-service principal and OIDC/JWT validation. Missing/unknown principal fails closed.

Example (Python):

```python
from hr_assistant.mcp.client import list_tools, call_tool
identity = HRRepository(connect()).identity("kavya.gill")  # resolve from users_roles
await list_tools(identity)
await call_tool(identity, "own_leave_balance", {})
```

A user cannot request another employee identifier through the exposed own-record tools. Manager direct-report rows are not returned by `own_leave_balance`; the repository is called with the authenticated Manager's own employee ID. PAYROLL_ADMIN cross-employee payslips fail closed in the shared repository because the current schema has no trusted employee-assignment source. API, MCP and repository tools share these rules.
