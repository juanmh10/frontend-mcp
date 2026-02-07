"""MCP Streamable HTTP Transport with SSE support.

Implements the MCP 2025-03-26 Streamable HTTP specification:
- POST /mcp: Client sends JSON-RPC, server responds with SSE or JSON
- GET /mcp: Client opens SSE stream for server messages
- DELETE /mcp: Client terminates session
"""

import json
import logging
import asyncio
from typing import Any, Dict, Optional, AsyncGenerator

from fastapi import APIRouter, Request, Response, HTTPException
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse

from .session import session_manager
from .tools import list_tools, execute_tool
from .config import get_settings


logger = logging.getLogger(__name__)

router = APIRouter()

# MCP Protocol version
PROTOCOL_VERSION = "2024-11-05"

# Server capabilities
SERVER_CAPABILITIES = {
    "tools": {"listChanged": False}
}

# Server info
SERVER_INFO = {
    "name": "frontend-mcp",
    "version": "0.1.0"
}


async def generate_sse_response(data: Any, event_id: Optional[str] = None) -> str:
    """Format data as SSE event."""
    json_data = json.dumps(data)
    if event_id:
        return f"id: {event_id}\ndata: {json_data}\n\n"
    return f"data: {json_data}\n\n"


async def handle_initialize(request_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    """Handle initialize request - create session and return capabilities."""
    session = session_manager.create_session()
    
    client_info = params.get("clientInfo", {})
    session_manager.mark_initialized(session.id, client_info)
    
    logger.info(f"New MCP session: {session.id}, client: {client_info.get('name', 'unknown')}")
    
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": SERVER_CAPABILITIES,
            "serverInfo": SERVER_INFO
        }
    }, session.id


async def handle_tools_list(request_id: Any) -> Dict[str, Any]:
    """Handle tools/list request."""
    tools = list_tools()
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema
                }
                for t in tools
            ]
        }
    }


async def handle_tools_call(request_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    """Handle tools/call request."""
    tool_name = params.get("name")
    arguments = params.get("arguments", {})
    
    if not tool_name:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32602,
                "message": "Missing tool name"
            }
        }
    
    result = await execute_tool(tool_name, arguments)
    
    if result.success:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result.data) if isinstance(result.data, dict) else str(result.data)
                    }
                ],
                "isError": False
            }
        }
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": result.error or "Unknown error"
                    }
                ],
                "isError": True
            }
        }


async def route_jsonrpc(message: Dict[str, Any]) -> tuple[Dict[str, Any], Optional[str]]:
    """Route JSON-RPC message to appropriate handler."""
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params", {})
    
    session_id = None
    
    if method == "initialize":
        response, session_id = await handle_initialize(request_id, params)
        return response, session_id
    
    elif method == "notifications/initialized":
        # Client notification - no response needed
        return None, None
    
    elif method == "tools/list":
        response = await handle_tools_list(request_id)
        return response, None
    
    elif method == "tools/call":
        response = await handle_tools_call(request_id, params)
        return response, None
    
    elif method == "ping":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {}
        }, None
    
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32601,
                "message": f"Method not found: {method}"
            }
        }, None


async def sse_generator(response_data: Dict[str, Any]) -> AsyncGenerator[str, None]:
    """Generate SSE events from response data."""
    yield generate_sse_response(response_data)


@router.post("/mcp")
async def mcp_post(request: Request):
    """Handle MCP POST requests - client sends JSON-RPC messages."""
    settings = get_settings()
    
    # Validate Authorization if configured
    if settings.bearer_token:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
        token = auth_header.replace("Bearer ", "", 1)
        if token != settings.bearer_token:
            raise HTTPException(status_code=403, detail="Invalid Bearer token")
    
    # Check Accept header
    accept = request.headers.get("Accept", "")
    wants_sse = "text/event-stream" in accept
    
    # Parse body
    try:
        body = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")
    
    # Handle single message or batch
    messages = body if isinstance(body, list) else [body]
    responses = []
    new_session_id = None
    
    for msg in messages:
        response, session_id = await route_jsonrpc(msg)
        if response:
            responses.append(response)
        if session_id:
            new_session_id = session_id
    
    # If no responses (all notifications), return 202
    if not responses:
        return Response(status_code=202)
    
    # Single response
    result = responses[0] if len(responses) == 1 else responses
    
    # Build response headers
    headers = {}
    if new_session_id:
        headers["Mcp-Session-Id"] = new_session_id
    
    # Return as SSE or JSON based on Accept header
    if wants_sse:
        # Format as SSE - stream that closes after sending response
        async def event_generator():
            json_data = json.dumps(result)
            yield f"data: {json_data}\n\n"
        
        headers["Cache-Control"] = "no-cache"
        headers["Connection"] = "keep-alive"
        
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers=headers
        )
    else:
        return Response(
            content=json.dumps(result),
            media_type="application/json",
            headers=headers
        )


@router.get("/mcp")
async def mcp_get(request: Request):
    """Handle MCP GET requests - open SSE stream for server messages."""
    settings = get_settings()
    
    # Validate Authorization if configured
    if settings.bearer_token:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
        token = auth_header.replace("Bearer ", "", 1)
        if token != settings.bearer_token:
            raise HTTPException(status_code=403, detail="Invalid Bearer token")
    
    # Check Accept header
    accept = request.headers.get("Accept", "")
    if "text/event-stream" not in accept:
        raise HTTPException(status_code=406, detail="Accept header must include text/event-stream")
    
    # For now, return an empty SSE stream (server-initiated messages not implemented)
    async def event_generator():
        # Keep connection alive with periodic pings
        while True:
            await asyncio.sleep(30)
            yield await generate_sse_response({"jsonrpc": "2.0", "method": "ping"})
    
    return EventSourceResponse(event_generator())


@router.delete("/mcp")
async def mcp_delete(request: Request):
    """Handle MCP DELETE requests - terminate session."""
    session_id = request.headers.get("Mcp-Session-Id")
    
    if not session_id:
        raise HTTPException(status_code=400, detail="Missing Mcp-Session-Id header")
    
    if session_manager.delete_session(session_id):
        logger.info(f"Session terminated: {session_id}")
        return Response(status_code=204)
    else:
        raise HTTPException(status_code=404, detail="Session not found")


# ============================================================================
# Root path handlers for Codex CLI compatibility
# Codex CLI sends requests to "/" not "/mcp"
# ============================================================================

@router.post("/")
async def root_post(request: Request):
    """Handle MCP POST requests at root path (for Codex CLI)."""
    return await mcp_post(request)


@router.get("/")
async def root_get(request: Request):
    """Handle MCP GET requests at root path (for Codex CLI)."""
    return await mcp_get(request)


@router.delete("/")
async def root_delete(request: Request):
    """Handle MCP DELETE requests at root path (for Codex CLI)."""
    return await mcp_delete(request)

