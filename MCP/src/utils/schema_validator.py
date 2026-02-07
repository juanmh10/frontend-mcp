"""Schema validation utilities for MCP tools.

Provides functions to load and validate JSON schemas for tool inputs and outputs.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Tuple, Optional

try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False

logger = logging.getLogger(__name__)

# Schema directory relative to this file
SCHEMA_DIR = Path(__file__).parent.parent.parent / "schemas"


def load_schema(tool_name: str, schema_type: str) -> Optional[Dict[str, Any]]:
    """Load a JSON schema file.
    
    Args:
        tool_name: Name of the tool (e.g., "frontend_contract_get")
        schema_type: Either "request" or "response"
        
    Returns:
        The loaded schema dict, or None if not found
    """
    path = SCHEMA_DIR / f"{tool_name}.{schema_type}.json"
    
    if not path.exists():
        logger.debug(f"Schema file not found: {path}")
        return None
        
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse schema {path}: {e}")
        return None


def validate_input(tool_name: str, data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Validate input data against the tool's request schema.
    
    Args:
        tool_name: Name of the tool to validate for
        data: The input data to validate
        
    Returns:
        Tuple of (is_valid, error_message)
        If valid, returns (True, None)
        If invalid, returns (False, error_description)
    """
    if not JSONSCHEMA_AVAILABLE:
        logger.debug("jsonschema not available, skipping validation")
        return True, None
        
    schema = load_schema(tool_name, "request")
    if schema is None:
        # No schema = no validation required
        return True, None
    
    try:
        jsonschema.validate(data, schema)
        return True, None
    except jsonschema.ValidationError as e:
        return False, str(e.message)
    except jsonschema.SchemaError as e:
        logger.error(f"Invalid schema for {tool_name}: {e}")
        return True, None  # Don't block on schema errors


def validate_output(tool_name: str, data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Validate output data against the tool's response schema.
    
    Args:
        tool_name: Name of the tool to validate for
        data: The output data to validate
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not JSONSCHEMA_AVAILABLE:
        return True, None
        
    schema = load_schema(tool_name, "response")
    if schema is None:
        return True, None
    
    try:
        jsonschema.validate(data, schema)
        return True, None
    except jsonschema.ValidationError as e:
        return False, str(e.message)
    except jsonschema.SchemaError as e:
        logger.error(f"Invalid schema for {tool_name}: {e}")
        return True, None


def get_available_schemas() -> Dict[str, list]:
    """List all available schemas by tool name.
    
    Returns:
        Dict mapping tool names to list of schema types ("request", "response")
    """
    schemas: Dict[str, list] = {}
    
    if not SCHEMA_DIR.exists():
        return schemas
        
    for path in SCHEMA_DIR.glob("*.json"):
        parts = path.stem.rsplit(".", 1)
        if len(parts) == 2:
            tool_name, schema_type = parts
            if tool_name not in schemas:
                schemas[tool_name] = []
            schemas[tool_name].append(schema_type)
    
    return schemas
