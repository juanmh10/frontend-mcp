"""Configuration management for MCP Server."""

import os
from typing import Optional
from pydantic import BaseModel, ConfigDict


class Settings(BaseModel):
    """Application settings loaded from environment variables."""
    
    model_config = ConfigDict(env_prefix="MCP_")
    
    # Server settings
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    
    # Authentication
    bearer_token: Optional[str] = None
    
    # Gemini defaults
    default_image_model: str = "gemini-2.5-flash-image"
    default_stack: str = "vite-react-ts"


def get_settings() -> Settings:
    """Load settings from environment variables."""
    return Settings(
        host=os.getenv("MCP_HOST", "0.0.0.0"),
        port=int(os.getenv("MCP_PORT", "8000")),
        debug=os.getenv("MCP_DEBUG", "false").lower() == "true",
        bearer_token=os.getenv("MCP_BEARER_TOKEN"),
        default_image_model=os.getenv("MCP_DEFAULT_IMAGE_MODEL", "gemini-2.5-flash-image"),
        default_stack=os.getenv("MCP_DEFAULT_STACK", "vite-react-ts"),
    )
