import asyncio
from hr_assistant.mcp.client import list_tools, call_tool
from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository

def test_mcp_exposes_only_readonly_identity_bound_tools():
    identity=HRRepository(connect()).identity("kavya.gill")
    async def scenario():
        tools=await list_tools(identity)
        names={t.name for t in tools}
        assert names=={"own_leave_balance","own_latest_payslip"}
        assert all("employee_id" not in str(t.inputSchema) for t in tools)
        result=await call_tool(identity,"own_leave_balance",{})
        assert not result.isError
    asyncio.run(scenario())
