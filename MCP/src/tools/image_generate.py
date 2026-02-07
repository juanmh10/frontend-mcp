"""Gemini Image Generation Tool.

Provides image generation via Gemini models with constraint support.
Follows schemas.md Gemini JSON payload standard.
"""

import base64
import logging
import os
import time
import uuid
from typing import Any, Dict, Literal, Optional

import httpx

from . import register_tool

# Optional GCS support for cloud fallback
try:
    from google.cloud import storage
    from datetime import timedelta
    GCS_AVAILABLE = True
except ImportError:
    GCS_AVAILABLE = False

# IAM authentication for Cloud Run signed URLs
try:
    import google.auth
    from google.auth.transport import requests as google_requests
    IAM_AUTH_AVAILABLE = True
except ImportError:
    IAM_AUTH_AVAILABLE = False

logger = logging.getLogger(__name__)

# Gemini API configuration
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Fallback directory for guaranteed image saves (local)
FALLBACK_DIR = os.environ.get("MCP_IMAGE_FALLBACK_DIR", "/tmp/mcp-images")

# GCS fallback configuration (cloud - preferred for Cloud Run)
GCS_FALLBACK_BUCKET = os.environ.get("MCP_GCS_FALLBACK_BUCKET", "mcp-image-fallback")

# Signed URL expiration (seconds) - agent CLI must download within this time
SIGNED_URL_EXPIRATION = int(os.environ.get("MCP_SIGNED_URL_EXPIRATION", "300"))  # 5 minutes default

# Cloud Run detection - K_SERVICE is automatically set by Cloud Run
# When running in Cloud Run, local filesystem is inaccessible to clients
IS_CLOUD_RUN = bool(os.environ.get("K_SERVICE"))

# Supported Gemini models for image generation
# Both models use :generateContent endpoint (not :predict like imagen-* models)
SUPPORTED_MODELS = {
    "gemini-2.5-flash-image": "gemini-2.5-flash-image",  # Nano Banana - fast, default
    "gemini-3-pro-image": "gemini-3-pro-image-preview"   # Nano Banana Pro - premium quality
}

# Default timeout for image generation (can be slow)
DEFAULT_TIMEOUT = 120.0


class GeminiAPIError(Exception):
    """Custom exception for Gemini API failures."""
    pass


def _generate_v4_signed_url_iam(blob, expiration_seconds: int) -> str:
    """
    Generate V4 signed URL using IAM Signing API.
    
    Required in Cloud Run where compute credentials lack private key.
    Requires: roles/iam.serviceAccountTokenCreator on the service account.
    
    Args:
        blob: The GCS blob object to sign
        expiration_seconds: URL expiration time in seconds
        
    Returns:
        V4 signed URL string
    """
    if not IAM_AUTH_AVAILABLE:
        raise GeminiAPIError(
            "google-auth is required for IAM signing in Cloud Run. "
            "Install with: pip install google-auth"
        )
    
    credentials, project = google.auth.default()
    
    # Refresh credentials to get valid access token
    auth_request = google_requests.Request()
    credentials.refresh(auth_request)
    
    # Use IAM signing by passing service_account_email + access_token
    # This delegates signing to IAM Credentials API instead of local signing
    return blob.generate_signed_url(
        version="v4",
        expiration=timedelta(seconds=expiration_seconds),
        method="GET",
        service_account_email=credentials.service_account_email,
        access_token=credentials.token,
    )


def _build_gemini_payload(
    prompt: str,
    aspect_ratio: str,
    constraints: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Build validated Gemini JSON payload for image generation.
    
    Embeds constraints directly in the prompt text.
    Uses correct Gemini API format for image generation models.
    """
    # Embed constraints in prompt text
    final_prompt = prompt
    if constraints:
        constraint_parts = []
        if constraints.get("no_logos"):
            constraint_parts.append("Do not include any logos or brand marks.")
        if constraints.get("no_readable_text"):
            constraint_parts.append("Do not include any readable text or letters.")
        if constraints.get("palette"):
            palette_str = ", ".join(constraints["palette"])
            constraint_parts.append(f"Use only these colors: {palette_str}.")
        
        if constraint_parts:
            final_prompt = f"{prompt}. {' '.join(constraint_parts)}"
    
    # Add aspect ratio to prompt for guidance
    aspect_prompt = f"{final_prompt} Aspect ratio: {aspect_ratio}."
    
    return {
        "contents": [{
            "role": "user",
            "parts": [{"text": aspect_prompt}]
        }],
        "generationConfig": {
            "responseModalities": ["IMAGE"]
        }
    }


@register_tool(
    name="gemini_image_generate",
    description="""Generate images using Gemini models.

USAGE GUIDELINES:
- Default 1-2 images per project
- Maximum 3 images (user must explicitly request more)
- Default model: gemini-2.5-flash-image (fast)
- Premium model: gemini-3-pro-image (higher quality, use only if user requests)
- API key is read from GEMINI_API_KEY environment variable (or pass explicitly)

PROMPT BEST PRACTICES:
- ALWAYS specify background to match the web app theme
- Use theme_hint="dark" for dark-themed apps (auto-appends dark background context)
- Use theme_hint="light" for light-themed apps (auto-appends white/light context)
- Be specific: "minimalist illustration of [subject], flat design, muted colors"
- Avoid vague prompts like "hero image" - describe the actual visual content
- Use aspect_ratio matching intended placement (16:9 for hero, 1:1 for icons)

OUTPUT:
- Provide output_path to save images (e.g., public/images/hero.png)
- Returns base64_data if you need to embed inline""",
    input_schema={
        "type": "object",
        "properties": {
            "api_key": {
                "type": "string",
                "description": "Gemini API key (optional - reads from GEMINI_API_KEY env var if not provided)"
            },
            "model": {
                "type": "string",
                "enum": ["gemini-2.5-flash-image", "gemini-3-pro-image"],
                "description": "Model to use for generation"
            },
            "prompt": {
                "type": "string",
                "description": "Text prompt describing the image to generate"
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["1:1", "4:3", "16:9", "3:4", "9:16"],
                "description": "Aspect ratio for the generated image"
            },
            "image_size": {
                "type": "string",
                "enum": ["1K", "2K"],
                "default": "1K",
                "description": "Output image size"
            },
            "format": {
                "type": "string",
                "enum": ["png", "jpg"],
                "description": "Output format for the image"
            },
            "output_path": {
                "type": "string",
                "description": "REQUIRED: Path to save the generated image (prevents context overflow from base64)"
            },
            "constraints": {
                "type": "object",
                "description": "Optional constraints for image generation",
                "properties": {
                    "no_logos": {"type": "boolean"},
                    "no_readable_text": {"type": "boolean"},
                    "palette": {"type": "array", "items": {"type": "string"}}
                }
            },
            "theme_hint": {
                "type": "string",
                "enum": ["dark", "light"],
                "description": "App theme hint - auto-appends background context to prompt (dark: slate/dark bg, light: white/clean bg)"
            }
        },
        "required": ["prompt", "output_path"]
    }
)
async def gemini_image_generate(
    prompt: str,
    output_path: str,  # REQUIRED to prevent context overflow
    api_key: Optional[str] = None,
    model: str = "gemini-2.5-flash-image",
    aspect_ratio: str = "1:1",
    image_size: str = "1K",
    format: Literal["png", "jpg"] = "png",
    constraints: Optional[Dict[str, Any]] = None,
    theme_hint: Optional[Literal["dark", "light"]] = None
) -> Dict[str, Any]:
    """Generate an image using Gemini API.
    
    Args:
        api_key: Gemini API key
        prompt: Text description of the image
        model: Model to use (gemini-2.5-flash-image or gemini-3-pro-image)
        aspect_ratio: Aspect ratio (1:1, 4:3, 16:9, etc.)
        image_size: Output size (1K or 2K)
        format: Output format (png or jpg)
        output_path: Optional path to save the image
        constraints: Optional constraints (no_logos, no_readable_text, palette)
        
    Returns:
        Dict with mime_type, base64_data, model_used, and optionally saved_path
        
    Raises:
        ValueError: For invalid arguments
        GeminiAPIError: For Gemini API failures
        TimeoutError: For request timeouts
    """
    # Resolve API key from environment if not provided
    resolved_api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not resolved_api_key:
        raise ValueError("API key required: provide api_key parameter or set GEMINI_API_KEY environment variable")
    
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported model: {model}. Supported: {list(SUPPORTED_MODELS.keys())}")
    
    if image_size not in ["1K", "2K"]:
        raise ValueError(f"Unsupported image_size: {image_size}. Supported: 1K, 2K")
    
    
    model_id = SUPPORTED_MODELS[model]
    
    # Apply theme hint to prompt for consistent backgrounds
    final_prompt = prompt
    if theme_hint == "dark":
        final_prompt = f"{prompt}. On a dark slate background (#0f172a), modern and minimal."
    elif theme_hint == "light":
        final_prompt = f"{prompt}. On a clean white background, minimal and professional."
    
    # Build the API request using standardized payload builder
    # All Gemini models use :generateContent endpoint
    url = f"{GEMINI_API_BASE}/models/{model_id}:generateContent"
    payload = _build_gemini_payload(final_prompt, aspect_ratio, constraints)
    
    headers = {
        "Content-Type": "application/json"
    }
    
    params = {
        "key": resolved_api_key
    }
    
    logger.info(f"Generating image with model {model}, aspect_ratio={aspect_ratio}")
    
    # Start timing for metrics
    start_time = time.time()
    
    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(
                url,
                json=payload,
                headers=headers,
                params=params
            )
            response.raise_for_status()
            
            result = response.json()
            
            # Extract image data from response
            candidates = result.get("candidates", [])
            if not candidates:
                raise GeminiAPIError("No image generated in response")
            
            parts = candidates[0].get("content", {}).get("parts", [])
            
            image_data = None
            mime_type = f"image/{format}"
            for part in parts:
                if "inlineData" in part:
                    image_data = part["inlineData"]["data"]
                    mime_type = part["inlineData"].get("mimeType", mime_type)
                    break
            
            if not image_data:
                raise GeminiAPIError("No image data found in response")
            
            # Decode image data once
            image_bytes = base64.b64decode(image_data)
            
            # ROBUST SAVE: Cloud Run uses GCS, local dev uses filesystem
            # Cloud Run filesystem is ephemeral and inaccessible to clients
            actual_save_path = output_path
            used_fallback = False
            save_error = None
            signed_url = None
            download_required = False
            
            # IN CLOUD RUN: Always use GCS (skip local attempt entirely)
            if IS_CLOUD_RUN:
                logger.info("Cloud Run detected - using GCS for image persistence")
                
                if not GCS_AVAILABLE:
                    raise GeminiAPIError(
                        "Cloud Run requires GCS for image persistence but google-cloud-storage is not installed. "
                        "Add 'google-cloud-storage' to requirements.txt."
                    )
                
                try:
                    client = storage.Client()
                    bucket = client.bucket(GCS_FALLBACK_BUCKET)
                    
                    # Generate unique blob name with original filename context
                    original_filename = os.path.basename(output_path)
                    unique_id = uuid.uuid4().hex[:8]
                    blob_name = f"generated/{unique_id}_{original_filename}"
                    blob = bucket.blob(blob_name)
                    
                    # Upload image bytes (bucket stays private!)
                    blob.upload_from_string(image_bytes, content_type=mime_type)
                    
                    # Generate V4 signed URL (no public bucket needed)
                    # Use IAM signing for Cloud Run (no local private key)
                    signed_url = _generate_v4_signed_url_iam(blob, SIGNED_URL_EXPIRATION)
                    
                    actual_save_path = f"gs://{GCS_FALLBACK_BUCKET}/{blob_name}"
                    download_required = True
                    logger.info(f"Image uploaded to GCS: {actual_save_path} (signed URL expires in {SIGNED_URL_EXPIRATION}s)")
                    
                except Exception as gcs_e:
                    raise GeminiAPIError(
                        f"GCS upload failed in Cloud Run: {gcs_e}. "
                        f"Verify bucket '{GCS_FALLBACK_BUCKET}' exists and service account has permissions."
                    )
            
            # LOCAL DEVELOPMENT: Try filesystem first, then fallbacks
            else:
                try:
                    # Ensure directory exists
                    parent_dir = os.path.dirname(output_path)
                    if parent_dir:
                        os.makedirs(parent_dir, exist_ok=True)
                    
                    with open(output_path, "wb") as f:
                        f.write(image_bytes)
                    
                    # Verify it actually saved
                    if not os.path.exists(output_path):
                        raise IOError("File not found after write")
                        
                    logger.info(f"Image saved to {output_path}")
                    
                except Exception as e:
                    save_error = str(e)
                    logger.warning(f"Failed to save to {output_path}: {e}. Trying fallbacks.")
                    
                    # Fallback 1: GCS (if available)
                    if GCS_AVAILABLE:
                        try:
                            client = storage.Client()
                            bucket = client.bucket(GCS_FALLBACK_BUCKET)
                            
                            original_filename = os.path.basename(output_path)
                            unique_id = uuid.uuid4().hex[:8]
                            blob_name = f"generated/{unique_id}_{original_filename}"
                            blob = bucket.blob(blob_name)
                            
                            blob.upload_from_string(image_bytes, content_type=mime_type)
                            
                            # Use IAM signing for Cloud Run (no local private key)
                            signed_url = _generate_v4_signed_url_iam(blob, SIGNED_URL_EXPIRATION)
                            
                            used_fallback = True
                            download_required = True
                            actual_save_path = f"gs://{GCS_FALLBACK_BUCKET}/{blob_name}"
                            logger.info(f"Image uploaded to GCS fallback: {actual_save_path}")
                            
                        except Exception as gcs_e:
                            logger.warning(f"GCS fallback failed: {gcs_e}. Trying local fallback.")
                            # Continue to local fallback
                    
                    # Fallback 2: Local /tmp (last resort - may be ephemeral)
                    if not signed_url:  # Only if GCS didn't work
                        try:
                            os.makedirs(FALLBACK_DIR, exist_ok=True)
                            
                            original_filename = os.path.basename(output_path)
                            unique_id = uuid.uuid4().hex[:8]
                            fallback_filename = f"{unique_id}_{original_filename}"
                            actual_save_path = os.path.join(FALLBACK_DIR, fallback_filename)
                            
                            with open(actual_save_path, "wb") as f:
                                f.write(image_bytes)
                            
                            if not os.path.exists(actual_save_path):
                                raise IOError("Local fallback save failed")
                            
                            used_fallback = True
                            logger.info(f"Image saved to local fallback: {actual_save_path}")
                            
                        except Exception as local_e:
                            raise GeminiAPIError(
                                f"CRITICAL: All save attempts failed. "
                                f"Original: {save_error}, Local: {local_e}. Image data lost."
                            )
            
            # Calculate metrics
            if actual_save_path.startswith('gs://'):
                file_size = len(image_bytes)
            else:
                file_size = os.path.getsize(actual_save_path)
            
            generation_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Image generation complete: {actual_save_path} ({file_size} bytes, {generation_time_ms}ms)")
            
            # Build response - TOKEN POLICY: NEVER return base64_data
            response = {
                "saved_path": actual_save_path,
                "requested_path": output_path,
                "file_exists": True,
                "file_size_bytes": file_size,
                "mime_type": mime_type,
                "model_used": model,
                "aspect_ratio": aspect_ratio,
                "generation_time_ms": generation_time_ms,
            }
            
            # Add download info for GCS-based storage
            if download_required and signed_url:
                response["download_required"] = True
                response["download_url"] = signed_url
                response["download_expires_in_seconds"] = SIGNED_URL_EXPIRATION
                response["save_to"] = output_path
                response["_instruction"] = (
                    f"Image stored in cloud. Download via 'download_url' and save to '{output_path}'. "
                    f"URL expires in {SIGNED_URL_EXPIRATION} seconds."
                )
            elif used_fallback:
                response["used_fallback"] = True
                response["fallback_reason"] = save_error
                response["_warning"] = f"Original path failed. Image in local fallback (may be ephemeral): {actual_save_path}"
            else:
                response["_note"] = "Image saved successfully. base64_data NEVER returned (token policy)."
            
            return response
            
    except httpx.HTTPStatusError as e:
        error_msg = f"Gemini API error: {e.response.status_code}"
        try:
            error_detail = e.response.json()
            if "error" in error_detail:
                error_msg += f" - {error_detail['error'].get('message', '')}"
        except Exception:
            error_msg += f" - {e.response.text[:200]}"
        raise GeminiAPIError(error_msg)
    except httpx.TimeoutException:
        raise TimeoutError(f"Gemini API request timed out after {DEFAULT_TIMEOUT}s")
    except GeminiAPIError:
        raise
    except Exception as e:
        raise GeminiAPIError(f"Image generation failed: {str(e)}")


