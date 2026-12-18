"""Read-only MCP server entry point over stdio; auth identity comes from process configuration."""
import asyncio, os
from mcp.server.fastmcp import FastMCP
from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.security.identity import AuthorizationError

mcp=FastMCP("deccan-hr-readonly")
def current():
    username=os.getenv("MCP_DEMO_USERNAME","")
    user=HRRepository(connect()).identity(username)
    if not user: raise AuthorizationError("MCP server identity is not configured")
    return user
@mcp.tool()
def own_leave_balance() -> list[dict]:
    "Return the authenticated MCP principal's own leave balance."
    identity = current()
    return HRRepository(connect()).leave_balances(identity, identity.employee_id)
@mcp.tool()
def own_latest_payslip() -> dict | None:
    "Return the authenticated MCP principal's latest permitted payslip."
    return HRRepository(connect()).latest_payslip(current())
if __name__ == "__main__": mcp.run()
