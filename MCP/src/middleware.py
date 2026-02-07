"""Security middleware for MCP Server.

Provides Bearer token authentication for protected endpoints.
"""

import logging
from typing import Callable

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from .config import get_settings


logger = logging.getLogger(__name__)


class BearerTokenMiddleware(BaseHTTPMiddleware):
    """Validate Bearer token for authenticated endpoints.
    
    Authentication is only enforced if MCP_BEARER_TOKEN is set in the environment.
    This allows for development mode without authentication.
    """
    
    # Paths that don't require middleware authentication
    # Note: /mcp and / handle their own auth in the SSE router
    PUBLIC_PATHS = {"/health", "/docs", "/openapi.json", "/redoc", "/mcp", "/"}
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        settings = get_settings()
        
        # Skip auth for public paths
        if request.url.path in self.PUBLIC_PATHS:
            return await call_next(request)
        
        # Skip if no token configured (development mode)
        if not settings.bearer_token:
            return await call_next(request)
        
        # Validate Bearer token
        auth_header = request.headers.get("Authorization", "")
        
        if not auth_header:
            logger.warning(f"Missing Authorization header for {request.url.path}")
            raise HTTPException(
                status_code=401,
                detail="Missing Authorization header"
            )
        
        if not auth_header.startswith("Bearer "):
            logger.warning(f"Invalid Authorization format for {request.url.path}")
            raise HTTPException(
                status_code=401,
                detail="Invalid Authorization format. Expected: Bearer <token>"
            )
        
        token = auth_header.replace("Bearer ", "", 1)
        
        if token != settings.bearer_token:
            logger.warning(f"Invalid Bearer token for {request.url.path}")
            raise HTTPException(
                status_code=403,
                detail="Invalid Bearer token"
            )
        
        return await call_next(request)
