"""Session management for MCP Streamable HTTP transport."""

import uuid
import time
from typing import Dict, Optional, Any
from dataclasses import dataclass, field


@dataclass
class Session:
    """MCP session data."""
    id: str
    created_at: float
    initialized: bool = False
    client_info: Dict[str, Any] = field(default_factory=dict)
    

class SessionManager:
    """Simple in-memory session manager for MCP."""
    
    def __init__(self, ttl_seconds: int = 3600):
        self._sessions: Dict[str, Session] = {}
        self._ttl = ttl_seconds
    
    def create_session(self) -> Session:
        """Create a new session with unique ID."""
        session_id = str(uuid.uuid4())
        session = Session(
            id=session_id,
            created_at=time.time()
        )
        self._sessions[session_id] = session
        return session
    
    def get_session(self, session_id: str) -> Optional[Session]:
        """Get session by ID, returns None if expired or not found."""
        session = self._sessions.get(session_id)
        if session is None:
            return None
        
        # Check expiration
        if time.time() - session.created_at > self._ttl:
            self.delete_session(session_id)
            return None
        
        return session
    
    def delete_session(self, session_id: str) -> bool:
        """Delete a session. Returns True if deleted, False if not found."""
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False
    
    def mark_initialized(self, session_id: str, client_info: Dict[str, Any] = None) -> bool:
        """Mark session as initialized after handshake."""
        session = self.get_session(session_id)
        if session:
            session.initialized = True
            if client_info:
                session.client_info = client_info
            return True
        return False


# Global session manager instance
session_manager = SessionManager()
