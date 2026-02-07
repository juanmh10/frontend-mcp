"""MCP Tools Registry.

This module provides the tool registry and base interface for all MCP tools.
Implements MCP best practices including structured errors with isError pattern.
"""

import logging
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ToolDefinition(BaseModel):
    """Definition of an MCP tool."""
    
    name: str
    description: str
    input_schema: Dict[str, Any]


class ToolResult(BaseModel):
    """Result from executing a tool.
    
    Follows MCP error handling best practices:
    - success: whether the tool completed successfully
    - isError: flag for the model to know it should self-correct
    - error_type: categorized error type for structured handling
    """
    
    success: bool
    data: Any = None
    error: Optional[str] = None
    isError: bool = False  # MCP error flag for self-correction
    error_type: Optional[str] = None  # e.g., "invalid_arguments", "timeout"


# Tool registry - maps tool names to their implementations
_tool_registry: Dict[str, Callable] = {}
_tool_definitions: List[ToolDefinition] = []


def register_tool(
    name: str,
    description: str,
    input_schema: Dict[str, Any]
) -> Callable:
    """Decorator to register a tool function."""
    def decorator(func: Callable) -> Callable:
        _tool_registry[name] = func
        _tool_definitions.append(ToolDefinition(
            name=name,
            description=description,
            input_schema=input_schema
        ))
        return func
    return decorator


def get_tool(name: str) -> Optional[Callable]:
    """Get a tool by name."""
    return _tool_registry.get(name)


def list_tools() -> List[ToolDefinition]:
    """List all registered tools."""
    return _tool_definitions


async def execute_tool(name: str, arguments: Dict[str, Any]) -> ToolResult:
    """Execute a tool by name with the given arguments.
    
    Implements MCP best practices:
    - Validates input against JSON schema before execution
    - Returns structured errors with isError flag for model self-correction
    - Logs execution for observability
    
    Error types returned:
    - unknown_tool: Tool name not found
    - invalid_arguments: Schema validation failed
    - validation_error: ValueError during execution
    - gemini_api_failure: Gemini API specific failures
    - timeout: Request timeout
    - execution_error: Other execution errors
    """
    tool = get_tool(name)
    if tool is None:
        return ToolResult(
            success=False,
            error=f"Tool '{name}' not found",
            isError=True,
            error_type="unknown_tool"
        )
    
    # Validate input against schema
    try:
        from ..utils.schema_validator import validate_input
        is_valid, error_msg = validate_input(name, arguments)
        if not is_valid:
            logger.warning(f"Invalid arguments for {name}: {error_msg}")
            return ToolResult(
                success=False,
                error=f"Invalid arguments: {error_msg}",
                isError=True,
                error_type="invalid_arguments"
            )
    except ImportError:
        # Schema validation not available, continue without it
        pass
    
    try:
        result = await tool(**arguments)
        
        # Apply response size limits to protect context window
        try:
            from ..utils.response_limiter import limit_response
            limited_result, was_truncated = limit_response(name, result)
            if was_truncated:
                logger.warning(f"Response from {name} was truncated to protect context window")
            return ToolResult(success=True, data=limited_result)
        except ImportError:
            # Response limiter not available, return as-is
            return ToolResult(success=True, data=result)
    except ValueError as e:
        # Expected validation errors
        return ToolResult(
            success=False, 
            error=str(e),
            isError=True,
            error_type="validation_error"
        )
    except TimeoutError as e:
        return ToolResult(
            success=False,
            error=str(e),
            isError=True,
            error_type="timeout"
        )
    except Exception as e:
        # Check for GeminiAPIError
        error_type = "execution_error"
        if type(e).__name__ == "GeminiAPIError":
            error_type = "gemini_api_failure"
        
        logger.exception(f"Tool {name} failed with error: {e}")
        return ToolResult(
            success=False, 
            error=str(e),
            isError=True,
            error_type=error_type
        )

