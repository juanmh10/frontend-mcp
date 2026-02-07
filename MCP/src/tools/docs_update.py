"""Documentation Update Tool.

Provides tools for updating the /docs folder content with project traceability.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import register_tool


logger = logging.getLogger(__name__)


@register_tool(
    name="frontend_docs_update",
    description="Update the /docs folder with contract, IDs mapping, or changelog entries.",
    input_schema={
        "type": "object",
        "properties": {
            "doc_type": {
                "type": "string",
                "enum": ["contract", "ids", "changelog"],
                "description": "Type of documentation to update"
            },
            "project_id": {
                "type": "string",
                "description": "Project identifier for traceability"
            },
            "change_summary": {
                "type": "string",
                "description": "Summary of changes being documented"
            },
            "id_mappings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "section": {"type": "string"},
                        "file": {"type": "string"}
                    }
                },
                "description": "Mapping of IDs to sections and component files"
            },
            "contract_updates": {
                "type": "object",
                "description": "Updates to apply to the contract document"
            }
        },
        "required": ["doc_type"]
    }
)
async def frontend_docs_update(
    doc_type: str,
    project_id: Optional[str] = None,
    change_summary: Optional[str] = None,
    id_mappings: Optional[List[Dict[str, str]]] = None,
    contract_updates: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Update documentation files.
    
    Args:
        doc_type: Type of doc to update (contract, ids, changelog)
        project_id: Project identifier for traceability
        change_summary: Description of changes (required for changelog)
        id_mappings: ID to section/file mappings (for ids doc_type)
        contract_updates: Updates to apply (for contract doc_type)
        
    Returns:
        Dict with file path, content, action, and metadata
    """
    logger.info(f"Updating documentation: type={doc_type}, project_id={project_id}")
    
    if doc_type == "changelog":
        return _generate_changelog_entry(
            change_summary or "No summary provided",
            project_id
        )
    
    elif doc_type == "ids":
        return _generate_ids_update(
            id_mappings or [],
            project_id
        )
    
    elif doc_type == "contract":
        return _generate_contract_update(
            contract_updates or {},
            project_id
        )
    
    else:
        raise ValueError(f"Unknown doc_type: {doc_type}")


def _generate_changelog_entry(
    summary: str,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """Generate a changelog entry in Keep A Changelog format."""
    timestamp = datetime.now().isoformat()
    date_str = datetime.now().strftime("%Y-%m-%d")
    
    # Build header with optional project_id
    header = f"## [{date_str}]"
    if project_id:
        header += f" - {project_id}"
    
    entry = f"""{header}

### Changed
- {summary}
"""
    
    return {
        "file": "docs/CHANGELOG.md",
        "content": entry,
        "action": "append",
        "timestamp": timestamp
    }


def _generate_ids_update(
    mappings: List[Dict[str, str]],
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """Generate IDS.md content from mappings with test hooks."""
    content = "# Section ID Mappings\n\n"
    
    if project_id:
        content += f"**Project ID:** `{project_id}`\n\n"
    
    content += "> This file maps stable section IDs to their component files.\n"
    content += "> Use these IDs for targeted updates and testing.\n\n"
    
    content += "| ID | Section | File | Test Hook |\n"
    content += "|-----|---------|------|----------|\n"
    
    for mapping in mappings:
        id_val = mapping.get("id", "")
        section = mapping.get("section", "")
        file = mapping.get("file", "")
        
        # Generate data-testid per schemas.md convention
        # Format: proj:{project_id}__cmp:{component_id}
        proj = project_id or "unknown"
        test_hook = f"proj:{proj}__cmp:{id_val}"
        
        content += f"| `{id_val}` | {section} | `{file}` | `{test_hook}` |\n"
    
    return {
        "file": "docs/IDS.md",
        "content": content,
        "action": "replace",
        "mappings_count": len(mappings)
    }


def _generate_contract_update(
    updates: Dict[str, Any],
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """Generate CONTRACT.md updates."""
    content = "# Frontend Contract\n\n"
    content += "This document summarizes the frontend stack and design rules.\n\n"
    
    if project_id:
        content += f"**Project ID:** `{project_id}`\n\n"
    
    updates_applied = []
    
    if "stack" in updates:
        content += "## Stack\n"
        for key, value in updates["stack"].items():
            content += f"- **{key}**: {value}\n"
        content += "\n"
        updates_applied.append("stack")
    
    if "tokens" in updates:
        content += "## Design Tokens\n"
        content += "See `tailwind.config.js` for full token definitions.\n\n"
        updates_applied.append("tokens")
    
    if "sections" in updates:
        content += "## Required Sections\n"
        for section in updates.get("sections", []):
            content += f"- `{section}`\n"
        content += "\n"
        updates_applied.append("sections")
    
    return {
        "file": "docs/CONTRACT.md",
        "content": content,
        "action": "replace",
        "updates_applied": updates_applied
    }

