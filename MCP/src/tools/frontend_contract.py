"""Frontend Contract Tools.

Provides tools for getting and validating the frontend contract.
Implements accessibility checks, design token validation, and generic content detection.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Literal, Sequence

from . import register_tool


# Contract file location
CONTRACTS_DIR = Path(__file__).parent.parent.parent / "contracts"


def _load_contract(name: str = "default") -> Dict[str, Any]:
    """Load a contract from file.
    
    Args:
        name: Contract preset name (default: "default")
        
    Returns:
        The loaded contract dict
        
    Raises:
        FileNotFoundError: If contract file doesn't exist
    """
    path = CONTRACTS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"Contract '{name}' not found at {path}")
    
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@register_tool(
    name="frontend_contract_get",
    description="Get the frontend contract defining stack, design system, typing, IDs, and accessibility rules.",
    input_schema={
        "type": "object",
        "properties": {
            "format": {
                "type": "string",
                "enum": ["json", "markdown"],
                "description": "Output format for the contract"
            },
            "preset": {
                "type": "string",
                "description": "Contract preset name (default: 'default')"
            }
        }
    }
)
async def frontend_contract_get(
    format: str = "json",
    preset: str = "default"
) -> Dict[str, Any]:
    """Return the frontend contract.
    
    Args:
        format: Output format ('json' or 'markdown')
        preset: Contract preset name
        
    Returns:
        The contract in the requested format
    """
    contract = _load_contract(preset)
    
    if format == "markdown":
        return {"content": _contract_to_markdown(contract)}
    return contract


@register_tool(
    name="frontend_contract_validate_and_patch",
    description="Validate project files against the frontend contract and optionally patch violations.",
    input_schema={
        "type": "object",
        "properties": {
            "files": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"}
                    }
                },
                "description": "Files to validate"
            },
            "mode": {
                "type": "string",
                "enum": ["report", "patch"],
                "description": "report: return violations, patch: return patched content"
            }
        },
        "required": ["files", "mode"]
    }
)
async def frontend_contract_validate_and_patch(
    files: List[Dict[str, str]],
    mode: Literal["report", "patch"] = "report"
) -> Dict[str, Any]:
    """Validate and optionally patch files against the contract.
    
    Validates for:
    - Missing/incorrect section IDs
    - Generic content patterns
    - TypeScript 'any' usage
    - Missing ARIA labels on interactive elements
    - Images without alt text
    - Arbitrary hex colors (not using design tokens)
    """
    contract = _load_contract()
    violations: List[Dict[str, Any]] = []
    patched_files: List[Dict[str, Any]] = []

    # Global validations across files (prevents false positives from split components)
    violations.extend(_validate_section_ids_all(files, contract))
    violations.extend(_validate_tailwind_pipeline(files, contract))
    violations.extend(_validate_footer_presence(files, contract))
    
    for file in files:
        path = file.get("path", "")
        content = file.get("content", "")
        
        # Collect all violations for this file
        file_violations = []
        file_violations.extend(_validate_id_policy(path, content, contract))
        file_violations.extend(_validate_generic_content(path, content))
        file_violations.extend(_validate_typescript(path, content))
        file_violations.extend(_validate_accessibility(path, content))
        file_violations.extend(_validate_design_tokens(path, content))
        file_violations.extend(_validate_card_depth(path, content))
        file_violations.extend(_validate_contrast_risk(path, content))
        file_violations.extend(_validate_footer_completeness(path, content))
        
        violations.extend(file_violations)
        
        if mode == "patch" and file_violations:
            patched_content = _patch_file(path, content, file_violations)
            patched_files.append({
                "path": path,
                "content": patched_content,
                "changes": len(file_violations)
            })
    
    result: Dict[str, Any] = {
        "valid": len(violations) == 0,
        "violations": violations,
        "violation_count": len(violations)
    }
    
    if mode == "patch":
        result["patched_files"] = patched_files
    
    return result


def _validate_section_ids_all(
    files: Sequence[Dict[str, str]],
    contract: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Validate required section IDs across all provided files."""
    violations: List[Dict[str, Any]] = []
    required_ids = contract.get("sections", {}).get("required", [])
    if not required_ids:
        return violations

    combined = "\n".join(
        f.get("content", "")
        for f in files
        if str(f.get("path", "")).endswith((".html", ".tsx", ".jsx"))
    )
    if not combined:
        return violations

    for section_id in required_ids:
        pattern = rf'\bid=["\']{re.escape(section_id)}["\']'
        if not re.search(pattern, combined):
            violations.append({
                "type": "missing_id",
                "severity": "warning",
                "message": f"Missing required section ID: {section_id}",
                "file": "global"
            })

    return violations


def _validate_tailwind_pipeline(
    files: Sequence[Dict[str, str]],
    contract: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Validate Tailwind setup signals to avoid unprocessed CSS."""
    violations: List[Dict[str, Any]] = []
    css_contents = [
        f.get("content", "")
        for f in files
        if str(f.get("path", "")).endswith((".css", ".scss"))
    ]
    markup_contents = [
        f.get("content", "")
        for f in files
        if str(f.get("path", "")).endswith((".html", ".tsx", ".jsx"))
    ]
    combined_markup = "\n".join(markup_contents)
    uses_tailwind = bool(re.search(r'class(Name)?=["\'][^"\']*(?:\\btext-|\\bbg-|\\bflex\\b|\\bgrid\\b)', combined_markup))
    has_tailwind_directives = any("@tailwind" in css for css in css_contents)
    has_v4_import = any(re.search(r"@import\\s+['\\\"]tailwindcss['\\\"]", css) for css in css_contents)

    config_paths = {str(f.get("path", "")).lower() for f in files}
    has_tailwind_config = any("tailwind.config" in path for path in config_paths)
    has_postcss_config = any("postcss.config" in path for path in config_paths)

    if has_v4_import:
        violations.append({
            "type": "tailwind_v4_import",
            "severity": "error",
            "message": "Detected @import 'tailwindcss' (v4 syntax). Use @tailwind directives for v3.",
            "file": "global"
        })

    if uses_tailwind and not has_tailwind_directives:
        violations.append({
            "type": "tailwind_directives_missing",
            "severity": "warning",
            "message": "Tailwind classes detected but CSS lacks @tailwind directives.",
            "file": "global"
        })

    if uses_tailwind and (not has_tailwind_config or not has_postcss_config):
        missing = []
        if not has_tailwind_config:
            missing.append("tailwind.config.*")
        if not has_postcss_config:
            missing.append("postcss.config.*")
        violations.append({
            "type": "tailwind_config_missing",
            "severity": "warning",
            "message": f"Tailwind usage detected but missing config files: {', '.join(missing)}",
            "file": "global"
        })

    return violations


def _validate_footer_presence(
    files: Sequence[Dict[str, str]],
    contract: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Warn if no footer section is present in main page content."""
    violations: List[Dict[str, Any]] = []
    optional_ids = contract.get("sections", {}).get("optional", [])
    if "lp-footer" not in optional_ids:
        return violations

    combined = "\n".join(
        f.get("content", "")
        for f in files
        if str(f.get("path", "")).endswith((".html", ".tsx", ".jsx"))
    )
    if not combined:
        return violations

    if not re.search(r'\bid=["\']lp-footer["\']', combined):
        violations.append({
            "type": "missing_footer",
            "severity": "info",
            "message": "Optional footer section (lp-footer) not found. Consider adding a closing footer block.",
            "file": "global"
        })

    return violations


def _validate_id_policy(
    path: str,
    content: str,
    contract: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Ensure lp-* IDs are only applied to major section containers."""
    violations: List[Dict[str, Any]] = []
    if not path.endswith((".html", ".tsx", ".jsx")):
        return violations

    id_prefix = contract.get("sections", {}).get("idPrefix", "lp-")
    allowed_tags = {"section", "main", "header", "footer", "div", "article", "aside"}
    matches = re.findall(r'<([a-zA-Z][a-zA-Z0-9-]*)\\b[^>]*\\bid=["\\\'](' + re.escape(id_prefix) + r'[^"\\\']+)["\\\']', content)
    for tag, element_id in matches:
        tag_lower = tag.lower()
        if tag_lower not in allowed_tags:
            violations.append({
                "type": "id_policy",
                "severity": "warning",
                "message": f"ID '{element_id}' applied to non-container element <{tag_lower}>. Use IDs only on major section containers.",
                "file": path
            })
            break

    return violations


def _extract_class_values(content: str) -> List[List[str]]:
    """Extract class/className values as token lists."""
    class_values = re.findall(r'(?:class|className)=["\\\']([^"\\\']+)["\\\']', content)
    return [value.strip().split() for value in class_values if value.strip()]


def _validate_card_depth(path: str, content: str) -> List[Dict[str, Any]]:
    """Heuristic check for flat cards lacking depth treatments."""
    violations: List[Dict[str, Any]] = []
    if not path.endswith((".html", ".tsx", ".jsx")):
        return violations

    depth_prefixes = ("shadow", "ring", "border", "outline", "backdrop", "drop-shadow")
    class_lists = _extract_class_values(content)
    for classes in class_lists:
        has_rounded = any(cls.startswith("rounded") for cls in classes)
        has_bg = any(cls.startswith("bg-") for cls in classes)
        has_depth = any(cls.startswith(depth_prefixes) for cls in classes)
        if has_rounded and has_bg and not has_depth:
            violations.append({
                "type": "card_depth",
                "severity": "info",
                "message": "Card-like element with background and rounded corners lacks depth (border/shadow/backdrop).",
                "file": path
            })
            break

    return violations


def _validate_contrast_risk(path: str, content: str) -> List[Dict[str, Any]]:
    """Warn about small text paired with low-contrast accent colors."""
    violations: List[Dict[str, Any]] = []
    if not path.endswith((".html", ".tsx", ".jsx", ".css")):
        return violations

    small_text_tokens = {"text-xs", "text-[0.7rem]", "text-[0.75rem]", "text-[10px]", "text-[11px]", "text-[12px]"}
    accent_tokens = {"text-terracotta", "text-sage", "text-accent"}

    for classes in _extract_class_values(content):
        has_small = any(cls in small_text_tokens for cls in classes)
        has_accent = (
            any(cls in accent_tokens for cls in classes)
            or any(
                "text-[var(--" in cls
                and any(t in cls for t in ("terracotta", "sage", "accent"))
                for cls in classes
            )
        )
        if has_small and has_accent:
            violations.append({
                "type": "contrast_risk",
                "severity": "info",
                "message": "Small text uses accent color; contrast may be too low for legibility.",
                "file": path
            })
            break

    return violations


def _validate_footer_completeness(path: str, content: str) -> List[Dict[str, Any]]:
    """Heuristic checks for footer completeness if lp-footer is present."""
    violations: List[Dict[str, Any]] = []
    if not path.endswith((".html", ".tsx", ".jsx")):
        return violations

    if not re.search(r'\bid=["\']lp-footer["\']', content):
        return violations

    has_wordmark = re.search(r'\bAETHER\b', content, re.IGNORECASE) is not None
    has_contact = re.search(r'mailto:|@', content) is not None

    if not has_wordmark:
        violations.append({
            "type": "footer_incomplete",
            "severity": "info",
            "message": "Footer detected but missing visible wordmark (e.g., 'AETHER').",
            "file": path
        })

    if not has_contact:
        violations.append({
            "type": "footer_incomplete",
            "severity": "info",
            "message": "Footer detected but missing contact detail (e.g., email or link).",
            "file": path
        })

    return violations


def _validate_generic_content(path: str, content: str) -> List[Dict[str, Any]]:
    """Check for generic AI content patterns."""
    violations = []
    
    # Only check content files
    if not path.endswith((".html", ".tsx", ".jsx", ".md")):
        return violations
    
    # Generic AI phrases to avoid
    generic_patterns = [
        (r"AI[- ]powered", "AI-powered"),
        (r"leverag(e|ing) AI", "leveraging AI"),
        (r"cutting[- ]edge AI", "cutting-edge AI"),
        (r"revolutionary AI", "revolutionary AI"),
        (r"next[- ]generation", "next-generation"),
        (r"transform your", "transform your"),
        (r"unlock the power", "unlock the power"),
        (r"seamless(ly)? integrat", "seamlessly integrate"),
    ]
    
    for pattern, display_name in generic_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            violations.append({
                "type": "generic_content",
                "severity": "info",
                "message": f"Generic phrase detected: '{display_name}'",
                "file": path
            })
    
    return violations


def _validate_typescript(path: str, content: str) -> List[Dict[str, Any]]:
    """Validate TypeScript best practices."""
    violations = []
    
    if not path.endswith((".ts", ".tsx")):
        return violations
    
    # Check for 'any' type usage
    any_patterns = [r": any\b", r":any\b", r"as any\b"]
    for pattern in any_patterns:
        if re.search(pattern, content):
            violations.append({
                "type": "typescript_any",
                "severity": "warning",
                "message": "Usage of 'any' type detected",
                "file": path
            })
            break  # Only report once per file
    
    return violations


def _validate_accessibility(path: str, content: str) -> List[Dict[str, Any]]:
    """Validate accessibility requirements.
    
    Checks for:
    - Images without alt text (error)
    - Buttons without accessible name (warning)
    - Links without accessible text (warning)
    - Inputs without labels (warning)
    - Heading order issues (info)
    """
    violations = []
    
    if not path.endswith((".html", ".tsx", ".jsx")):
        return violations
    
    # Check for images without alt text
    # Match <img ... > that doesn't have alt= attribute
    img_without_alt = re.findall(r'<img\s+(?![^>]*\balt=)[^>]*>', content)
    if img_without_alt:
        violations.append({
            "type": "missing_alt_text",
            "severity": "error",
            "message": f"Found {len(img_without_alt)} image(s) without alt attribute",
            "file": path
        })
    
    # Check for buttons without accessible name
    # Look for <button> without aria-label AND without text content
    button_matches = re.findall(r'<button([^>]*)>([^<]*)<', content)
    for attrs, text_content in button_matches:
        if not text_content.strip() and 'aria-label' not in attrs:
            violations.append({
                "type": "missing_aria_label",
                "severity": "warning",
                "message": "Button lacks accessible name (no text content or aria-label)",
                "file": path
            })
            break  # Only report once
    
    # Check for links without accessible text
    # Look for <a> without text content and without aria-label
    link_matches = re.findall(r'<a\s+([^>]*)>([^<]*)<', content)
    for attrs, text_content in link_matches:
        if not text_content.strip() and 'aria-label' not in attrs:
            violations.append({
                "type": "missing_aria_label",
                "severity": "warning",
                "message": "Link (anchor) lacks accessible name (no text content or aria-label)",
                "file": path
            })
            break  # Only report once
    
    # Check for inputs without associated label or aria-label
    # Look for <input> without aria-label and without id (which would be linked to a label)
    input_matches = re.findall(r'<input\s+([^>]*)/?>', content)
    for attrs in input_matches:
        has_aria = 'aria-label' in attrs or 'aria-labelledby' in attrs
        has_id = 'id=' in attrs
        has_placeholder = 'placeholder=' in attrs
        if not has_aria and not has_id and not has_placeholder:
            violations.append({
                "type": "missing_aria_label",
                "severity": "warning",
                "message": "Input lacks accessible name (no aria-label, id for label, or placeholder)",
                "file": path
            })
            break  # Only report once
    
    # Check for heading order issues
    # Look for skipped heading levels (e.g., h1 -> h3)
    headings = re.findall(r'<h([1-6])[^>]*>', content)
    if headings:
        heading_levels = [int(h) for h in headings]
        for i in range(1, len(heading_levels)):
            if heading_levels[i] > heading_levels[i-1] + 1:
                violations.append({
                    "type": "heading_order",
                    "severity": "info",
                    "message": f"Heading level skipped: h{heading_levels[i-1]} followed by h{heading_levels[i]}",
                    "file": path
                })
                break  # Only report once
    
    return violations


def _validate_design_tokens(path: str, content: str) -> List[Dict[str, Any]]:
    """Check for arbitrary color values instead of design tokens."""
    violations = []
    
    # Check CSS, TSX, JSX, and style files
    if not any(path.endswith(ext) for ext in (".css", ".tsx", ".jsx", ".scss")):
        return violations
    
    # Find hex colors not inside var() calls
    # This is a simple heuristic - looks for hex colors
    hex_pattern = r'#[0-9a-fA-F]{3,6}\b'
    matches = re.findall(hex_pattern, content)
    
    # Exclude colors that appear to be in CSS variable definitions
    if matches:
        # Filter out matches that are likely variable definitions
        unique_colors = set(matches)
        if len(unique_colors) > 3:  # Only warn if many arbitrary colors
            violations.append({
                "type": "arbitrary_color",
                "severity": "info",
                "message": f"Found {len(unique_colors)} unique hex colors. Consider using design tokens.",
                "file": path
            })
    
    return violations


def _patch_file(
    path: str, 
    content: str, 
    violations: List[Dict[str, Any]]
) -> str:
    """Apply patches to fix violations where possible.
    
    Currently supports:
    - Removing generic content phrases
    """
    patched = content
    
    for violation in violations:
        if violation["type"] == "generic_content":
            # Extract the phrase from the message
            match = re.search(r"'([^']+)'", violation["message"])
            if match:
                phrase = match.group(1)
                # Remove the phrase (simple replacement)
                patched = re.sub(phrase, "", patched, flags=re.IGNORECASE)
    
    return patched


def _contract_to_markdown(contract: Dict[str, Any]) -> str:
    """Convert contract to markdown format."""
    md = "# Frontend Contract\n\n"
    md += f"**Version:** {contract.get('version', 'unknown')}\n\n"
    
    # Stack section
    stack = contract.get("stack", {})
    md += "## Stack\n"
    md += f"- **Framework:** {stack.get('framework', 'N/A')}\n"
    md += f"- **TypeScript Strict:** {stack.get('typescript', {}).get('strict', False)}\n"
    md += f"- **Styling:** {stack.get('styling', 'N/A')}\n"
    md += f"- **Package Manager:** {stack.get('packageManager', 'npm')}\n\n"
    
    # Section IDs
    sections = contract.get("sections", {})
    md += "## Section IDs\n"
    md += f"- **Required:** {', '.join(sections.get('required', []))}\n"
    md += f"- **Optional:** {', '.join(sections.get('optional', []))}\n"
    md += f"- **ID Prefix:** `{sections.get('idPrefix', 'lp-')}`\n\n"
    
    # Accessibility
    accessibility = contract.get("accessibility", {})
    if accessibility:
        md += "## Accessibility\n"
        md += f"- **Headings Order:** {accessibility.get('headingsOrder', True)}\n"
        md += f"- **Contrast Minimum:** {accessibility.get('contrastMinimum', 4.5)}\n"
        aria_required = accessibility.get('ariaLabelsRequired', [])
        if aria_required:
            md += f"- **ARIA Labels Required:** {', '.join(aria_required)}\n"
        md += "\n"

    # Quality checks
    quality = contract.get("qualityChecks", {})
    if quality:
        md += "## Quality Checks\n"
        tailwind = quality.get("tailwindPipeline", {})
        if tailwind:
            md += "- **Tailwind Pipeline:** Ensure config + v3 directives, avoid v4 import\n"
        footer = quality.get("footerCompleteness", {})
        if footer:
            md += "- **Footer Completeness:** Wordmark + contact channel recommended\n"
        contrast = quality.get("contrast", {})
        if contrast:
            md += "- **Contrast:** Small text should avoid accent hues\n"
        card_depth = quality.get("cardDepth", {})
        if card_depth:
            md += "- **Card Depth:** Use border/shadow/backdrop on cards\n"
        md += "\n"
    
    return md

