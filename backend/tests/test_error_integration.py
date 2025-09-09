"""
Integration tests for error handling across the application.

Tests error handling in:
- API endpoints
- WebSocket connections
- Service integrations
- Database operations
"""

import pytest
import json
from unittest.mock import Mock, patch, AsyncMock
from fastapi.testclient import TestClient
from fastapi import FastAPI

from main import app
from utils.errors import (
    ExternalServiceError,
    RateLimitError,
    ValidationError,
    DatabaseError
)


class TestAPIErrorHandling:
    """Test error handling in API endpoints."""
    
    def test_validation_error_response(self):
        """Test validation error response format."""
        client = TestClient(app)
        
        # Test invalid login request
        response = client.post("/auth/login", json={
            "email": "invalid-email",  # Invalid email format
            "password": "",  # Empty password
            "tenant_id": ""  # Empty tenant_id
        })
        
        # Should return validation error
        assert response.status_code == 422  # Unprocessable Entity
        data = response.json()
        
        # Check error response structure
        assert "detail" in data  # FastAPI validation error format
    
    def test_authentication_error_response(self):
        """Test authentication error response."""
        client = TestClient(app)
        
        # Test accessing protected endpoint without auth
        response = client.get("/auth/me")
        
        assert response.status_code == 401
        data = response.json()
        
        # Check structured error response
        assert "error_code" in data
        assert "message" in data
        assert "user_message" in data
        assert "category" in data
        assert data["category"] == "authentication"
    
    @patch('services.openrouter_service.openrouter_service.speech_to_text')
    def test_external_service_error_handling(self, mock_stt):
        """Test external service error handling."""
        client = TestClient(app)
        
        # Mock external service failure
        mock_stt.side_effect = ExternalServiceError(
            "STT service unavailable",
            error_code="STT_SERVICE_DOWN",
            user_message="Speech-to-text service is temporarily unavailable."
        )
        
        # First login to get session
        login_response = client.post("/auth/login", json={
            "email": "test@example.com",
            "password": "password",
            "tenant_id": "test-tenant"
        })
        assert login_response.status_code == 200
        
        # Test voice-to-text endpoint with AssemblyAI service failure
        with open("backend/tests/fixtures/test_audio.wav", "rb") as audio_file:
            response = client.post(
                "/api/voice-to-text",
                files={"file": ("test.wav", audio_file, "audio/wav")}
            )
        
        assert response.status_code == 503  # Service Unavailable
        data = response.json()
        
        assert data["error_code"] == "STT_SERVICE_DOWN"
        assert data["category"] == "external_service"
        assert "temporarily unavailable" in data["user_message"]


class TestWebSocketErrorHandling:
    """Test WebSocket error handling."""
    
    @pytest.mark.asyncio
    async def test_websocket_rate_limiting(self):
        """Test WebSocket rate limiting error handling."""
        from routers.websocket import websocket_handler
        from utils.errors import RateLimitError
        
        # Mock WebSocket
        websocket = AsyncMock()
        websocket.client_state = "CONNECTED"
        
        # Simulate rapid message sending
        session_id = "test-session"
        
        # Fill up the rate limit
        for _ in range(35):  # Exceed the 30 messages per minute limit
            websocket_handler.message_history[session_id] = [
                time.time() for _ in range(35)
            ]
        
        # Mock message data
        message_data = {
            "type": "chat_message",
            "query": "test query"
        }
        
        # Mock connection metadata
        websocket_handler.connection_metadata[session_id] = {
            "auth_context": Mock(user_id="user-123", tenant_id="tenant-456")
        }
        
        # Handle message - should trigger rate limit
        await websocket_handler.handle_message(websocket, session_id, message_data)
        
        # Check that error was sent
        websocket.send_text.assert_called()
        sent_data = json.loads(websocket.send_text.call_args[0][0])
        
        assert sent_data["type"] == "error"
        assert sent_data["error_code"] == "WS_RATE_LIMIT_EXCEEDED"
        assert "too quickly" in sent_data["message"].lower()


class TestServiceErrorRecovery:
    """Test error recovery mechanisms in services."""
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_recovery(self):
        """Test circuit breaker recovery mechanism."""
        from utils.errors import CircuitBreaker, ExternalServiceError
        
        # Create circuit breaker with low thresholds for testing
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=1)
        
        call_count = 0
        
        @cb
        async def test_service_call():
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise ValueError("Service failure")
            return "success"
        
        # First two calls should fail and open circuit
        with pytest.raises(ExternalServiceError):
            await test_service_call()
        
        with pytest.raises(ExternalServiceError):
            await test_service_call()
        
        # Circuit should be open now
        assert cb.state.value == "open"
        
        # Next call should be rejected without calling function
        with pytest.raises(ExternalServiceError) as exc_info:
            await test_service_call()
        assert "Circuit breaker is OPEN" in str(exc_info.value)
        assert call_count == 2  # Function wasn't called
        
        # Wait for recovery
        await asyncio.sleep(1.1)
        
        # Next call should succeed and close circuit
        result = await test_service_call()
        assert result == "success"
        assert cb.state.value == "closed"


# Import required modules
import time
import asyncio