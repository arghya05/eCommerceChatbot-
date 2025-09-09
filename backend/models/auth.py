"""
Authentication and session related data models.
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class AuthContext(BaseModel):
    """Authentication context containing user and tenant information."""
    user_id: str = Field(..., description="Unique identifier for the user")
    tenant_id: str = Field(..., description="Unique identifier for the tenant")
    session_id: str = Field(..., description="Unique identifier for the session")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "user_123",
                "tenant_id": "tenant_abc",
                "session_id": "session_xyz"
            }
        }


class User(BaseModel):
    """User data model."""
    id: str = Field(..., description="Unique identifier for the user")
    email: str = Field(..., description="User's email address")
    tenant_id: str = Field(..., description="Tenant the user belongs to")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="User creation timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "user_123",
                "email": "user@example.com",
                "tenant_id": "tenant_abc",
                "created_at": "2024-01-01T00:00:00Z"
            }
        }


class Session(BaseModel):
    """Session data model."""
    id: str = Field(..., description="Unique identifier for the session")
    user_id: str = Field(..., description="User ID this session belongs to")
    tenant_id: str = Field(..., description="Tenant ID this session belongs to")
    ip: Optional[str] = Field(None, description="IP address of the session")
    user_agent: Optional[str] = Field(None, description="User agent string")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Session creation timestamp")
    last_seen: datetime = Field(default_factory=datetime.utcnow, description="Last activity timestamp")
    expires_at: datetime = Field(..., description="Session expiration timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "session_xyz",
                "user_id": "user_123",
                "tenant_id": "tenant_abc",
                "ip": "192.168.1.1",
                "user_agent": "Mozilla/5.0...",
                "created_at": "2024-01-01T00:00:00Z",
                "last_seen": "2024-01-01T01:00:00Z",
                "expires_at": "2024-01-02T00:00:00Z"
            }
        }


class Conversation(BaseModel):
    """Conversation data model."""
    id: str = Field(..., description="Unique identifier for the conversation")
    user_id: str = Field(..., description="User ID this conversation belongs to")
    tenant_id: str = Field(..., description="Tenant ID this conversation belongs to")
    thread_id: str = Field(..., description="LangGraph thread ID for state persistence")
    title: Optional[str] = Field(None, description="Optional conversation title")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Conversation creation timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "conv_456",
                "user_id": "user_123",
                "tenant_id": "tenant_abc",
                "thread_id": "thread_789",
                "title": "Product search conversation",
                "created_at": "2024-01-01T00:00:00Z"
            }
        }