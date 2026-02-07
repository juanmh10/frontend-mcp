"""MCP Server - FastAPI Entry Point.

This is the main entry point for the Frontend-Oriented MCP Server.
Exposes /tools/list and /tools/call endpoints for MCP protocol.
"""

import logging
import time
from typing import Any, Dict, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import get_settings
from .tools import list_tools, execute_tool, ToolDefinition, ToolResult

# Import tool modules to register them
from .tools import frontend_contract
from .tools import image_generate
from .tools import docs_update


# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='{"time": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}'
)
logger = logging.getLogger(__name__)


# Request/Response Models
class ToolsListResponse(BaseModel):
    """Response for /tools/list endpoint."""
    tools: List[ToolDefinition]


class ToolCallRequest(BaseModel):
    """Request body for /tools/call endpoint."""
    name: str
    arguments: Dict[str, Any] = {}


class ToolCallResponse(BaseModel):
    """Response for /tools/call endpoint."""
    success: bool
    data: Any = None
    error: str | None = None
    isError: bool = False  # MCP error flag for self-correction
    error_type: str | None = None  # e.g., "invalid_arguments", "timeout"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    settings = get_settings()
    logger.info(f"MCP Server starting on {settings.host}:{settings.port}")
    yield
    logger.info("MCP Server shutting down")


# Create FastAPI app
app = FastAPI(
    title="Frontend MCP Server",
    description="MCP Server for Frontend-Oriented Gemini Image Tools",
    version="0.1.0",
    lifespan=lifespan
)

# Add CORS middleware for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add authentication middleware (only enforced if MCP_BEARER_TOKEN is set)
from .middleware import BearerTokenMiddleware
app.add_middleware(BearerTokenMiddleware)

# Include MCP Streamable HTTP (SSE) router for remote clients
from .mcp_http_sse import router as mcp_sse_router
app.include_router(mcp_sse_router)


@app.post("/tools/list", response_model=ToolsListResponse)
async def tools_list() -> ToolsListResponse:
    """List all available MCP tools."""
    tools = list_tools()
    logger.info(f"Listed {len(tools)} tools")
    return ToolsListResponse(tools=tools)


@app.post("/tools/call", response_model=ToolCallResponse)
async def tools_call(request: ToolCallRequest) -> ToolCallResponse:
    """Execute an MCP tool by name."""
    start_time = time.time()
    
    logger.info(f"Calling tool: {request.name}")
    
    result = await execute_tool(request.name, request.arguments)
    
    duration_ms = (time.time() - start_time) * 1000
    logger.info(
        f"Tool {request.name} completed: success={result.success}, "
        f"duration={duration_ms:.2f}ms"
    )
    
    return ToolCallResponse(
        success=result.success,
        data=result.data,
        error=result.error,
        isError=result.isError,
        error_type=result.error_type
    )


@app.get("/health")
async def health_check():
    """Health check endpoint for Cloud Run."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
