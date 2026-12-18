"""MCP stdio client helpers; call identity remains server-side in the MCP process."""
import os, sys
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from hr_assistant.security.identity import Identity

@asynccontextmanager
async def connect_mcp(identity: Identity):
    """Connect to the local read-only MCP server with a server-configured demo principal."""
    if not isinstance(identity, Identity):
        raise TypeError("A server-resolved Identity is required")
    env=os.environ.copy(); env["MCP_DEMO_USERNAME"]=identity.username
    params=StdioServerParameters(command=sys.executable,args=["-m","hr_assistant.mcp_server"],env=env)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            yield session

async def list_tools(identity: Identity):
    async with connect_mcp(identity) as session:
        result=await session.list_tools()
        return result.tools

async def call_tool(identity: Identity, name: str, arguments: dict):
    """Call an MCP tool after selecting the principal from trusted backend context."""
    async with connect_mcp(identity) as session:
        return await session.call_tool(name,arguments)

