#!/usr/bin/env python3
"""MCP Server - Stdio Transport using official MCP library.

This implements the MCP protocol over stdio compatible with Gemini CLI.
"""

import asyncio
import logging
import sys
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from .tools import list_tools, execute_tool

# Configure logging to stderr (stdout is used for JSON-RPC)
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format='{"time": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}'
)
logger = logging.getLogger(__name__)

# Import tool modules to register them
from .tools import frontend_contract
from .tools import image_generate
from .tools import docs_update


# Create MCP server instance
app = Server("frontend-mcp")


@app.list_tools()
async def handle_list_tools() -> list[Tool]:
    """List all available MCP tools."""
    tools = list_tools()
    logger.info(f"Listing {len(tools)} tools")
    
    return [
        Tool(
            name=tool.name,
            description=tool.description,
            inputSchema=tool.input_schema
        )
        for tool in tools
    ]


@app.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool execution requests."""
    logger.info(f"Calling tool: {name}")
    
    # Execute the tool
    result = await execute_tool(name, arguments)
    
    if result.success:
        # Return successful result as JSON string
        import json
        return [
            TextContent(
                type="text",
                text=json.dumps(result.data, indent=2)
            )
        ]
    else:
        # Return error message
        error_msg = result.error or "Unknown error occurred"
        logger.error(f"Tool {name} failed: {error_msg}")
        return [
            TextContent(
                type="text",
                text=f"Error: {error_msg}"
            )
        ]


async def main():
    """Main entry point for stdio server."""
    logger.info("Starting MCP stdio server...")
    
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
