"""Response Size Limiter for MCP Tools.

Prevents context window overflow by enforcing per-tool response size limits.
"""

import json
import logging
from typing import Any, Dict, Tuple

logger = logging.getLogger(__name__)


# Response size limits in characters (approximate: 1 token ≈ 4 chars)
# These limits protect the model's context window from overflow
RESPONSE_LIMITS: Dict[str, int] = {
    "gemini_image_generate": 2000,       # ~500 tokens - minimal, just paths
    "frontend_contract_get": 20000,      # ~5000 tokens - contracts can be large
    "frontend_contract_validate_and_patch": 16000,  # ~4000 tokens
    "frontend_docs_update": 4000,        # ~1000 tokens
    "default": 40000                     # ~10000 tokens fallback
}


def get_response_size(data: Any) -> int:
    """Get the approximate character size of a response."""
    if data is None:
        return 0
    try:
        return len(json.dumps(data))
    except (TypeError, ValueError):
        return len(str(data))


def limit_response(tool_name: str, data: Any) -> Tuple[Any, bool]:
    """Apply size limits to tool response data.
    
    Args:
        tool_name: Name of the tool that produced the response
        data: Response data from the tool
        
    Returns:
        Tuple of (possibly truncated data, was_truncated flag)
    """
    limit = RESPONSE_LIMITS.get(tool_name, RESPONSE_LIMITS["default"])
    size = get_response_size(data)
    
    if size <= limit:
        return data, False
    
    # Response exceeds limit - need to truncate
    logger.warning(
        f"Response from {tool_name} exceeds limit: {size} chars > {limit} limit. Truncating."
    )
    
    # If it's a dict, try to identify and remove large fields
    if isinstance(data, dict):
        truncated = _truncate_dict(data, limit, tool_name)
        return truncated, True
    
    # If it's a string, truncate with message
    if isinstance(data, str):
        max_len = limit - 100  # Leave room for truncation message
        return data[:max_len] + f"\n\n[TRUNCATED: Response too large ({size} chars)]", True
    
    # For other types, convert to string and truncate
    data_str = str(data)
    max_len = limit - 100
    return data_str[:max_len] + f"\n\n[TRUNCATED: Response too large ({size} chars)]", True


def _truncate_dict(data: Dict[str, Any], limit: int, tool_name: str) -> Dict[str, Any]:
    """Truncate a dictionary response by removing or trimming large fields."""
    result = {}
    
    # Fields that should NEVER be included (known to cause overflow)
    BANNED_FIELDS = {"base64_data", "image_data", "raw_content", "full_content"}
    
    # Fields to prioritize keeping
    PRIORITY_FIELDS = {"saved_path", "success", "error", "isError", "path", "file", "summary"}
    
    current_size = 0
    
    # First pass: add priority fields
    for key in PRIORITY_FIELDS:
        if key in data and key not in BANNED_FIELDS:
            field_size = get_response_size({key: data[key]})
            if current_size + field_size < limit:
                result[key] = data[key]
                current_size += field_size
    
    # Second pass: add remaining fields that fit
    for key, value in data.items():
        if key in result or key in BANNED_FIELDS:
            continue
            
        field_size = get_response_size({key: value})
        
        if current_size + field_size < limit:
            result[key] = value
            current_size += field_size
        else:
            # Field too large - try to truncate if string
            if isinstance(value, str) and len(value) > 500:
                remaining = limit - current_size - 100
                if remaining > 100:
                    result[key] = value[:remaining] + "... [truncated]"
                    current_size = limit
    
    # Add truncation notice
    result["_truncated"] = True
    result["_truncation_reason"] = f"Response exceeded {limit} char limit for {tool_name}"
    
    return result
