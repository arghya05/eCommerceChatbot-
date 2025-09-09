"""
Integration tests for security measures including rate limiting and CSRF protection.

This module tests the complete security stack working together:
- Rate limiting + CSRF protection
- Security middleware + Auth middleware
- WebSocket rate limiting
- End-to-end security scenarios
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI, Request, Depends
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware

from middleware.security_middleware import SecurityMiddleware, generate_csrf_token_for_user
from middleware.rate_limit_middleware import RateLimitMiddleware
from middleware.auth_middleware import AuthMiddleware, get_auth_context
from models.auth import AuthContext
from services.rate_limiter import RateLimitConfig
from utils.errors import RateLimitError, ValidationError, AuthorizationError


class MockAuthMiddleware(BaseHTTPMiddleware):
    """Mock authentication middleware for testing."""
    
    async def dispatch(self, request, call_next):
        # Set mock auth context for authenticated endpoints
        if request.url.path.startswith("/auth/") and request.url.path != "/auth/login":
            request.state.auth = AuthContext(
                user_id="test_user",
                tenant_id="test_tenant",
                session_id="test_session"
            )
        elif request.url.path.startswith("/api/"):
            request.state.auth = AuthContext(
                user_id="test_user",
                tenant_id="test_tenant", 
                session_id="test_session"
            )
        
        return await call_next(request)


class TestSecurityStackIntegration:
    """Test complete security stack integration."""
    
    @pytest.fixture
    def app_with_full_security(self):
        """Create FastAPI app with complete security stack."""
        app = FastAPI()
        
        # Add middleware in correct order (reverse of execution order)
        app.add_middleware(MockAuthMiddleware)
        app.add_middleware(SecurityMiddleware)
        app.add_middleware(RateLimitMiddleware)
        
        @app.get("/health")
        async def health():
            return {"status": "ok"}
        
        @app.post("/auth/login")
        async def login():
            return {"message": "login success"}
        
        @app.post("/auth/logout")
        async def logout(auth_context: AuthContext = Depends(get_auth_context)):
            return {"message": "logout success"}
        
        @app.post("/api/voice-to-text")
        async def voice_to_text(auth_context: AuthContext = Depends(get_auth_context)):
            return {"transcript": "test"}
        
        @app.get("/api/test")
        async def test_endpoint(auth_context: AuthContext = Depends(get_auth_context)):
            return {"message": "test"}
        
        return app
    
    def test_health_endpoint_bypasses_security(self, app_with_full_security):
        """Test that health endpoint bypasses rate limiting and security checks."""
        client = TestClient(app_with_full_security)
        
        # Health endpoint should work without any security measures
        response = client.get("/health")
        assert response.status_code == 200
        
        # Should not have rate limit headers (exempt from rate limiting)
        assert "X-RateLimit-Remaining" not in response.headers
    
    def test_login_endpoint_rate_limiting(self, app_with_full_security):
        """Test that login endpoint has stricter rate limiting."""
        client = TestClient(app_with_full_security)
        
        # Login should work initially
        response = client.post("/auth/login", json={"email": "test@example.com"})
        assert response.status_code == 200
        
        # Should have rate limit headers
        assert "X-RateLimit-Remaining" in response.headers
    
    def test_csrf_protection_on_logout(self, app_with_full_security):
        """Test CSRF protection on logout endpoint."""
        client = TestClient(app_with_full_security)
        
        # Logout without CSRF token should fail
        response = client.post("/auth/logout", json={})
        assert response.status_code == 403
        
        response_data = response.json()
        assert response_data["error_code"] == "CSRF_TOKEN_MISSING"
    
    def test_csrf_protection_with_valid_token(self, app_with_full_security):
        """Test CSRF protection with valid token."""
        # Generate valid CSRF token
        auth_context = AuthContext(
            user_id="test_user",
            tenant_id="test_tenant",
            session_id="test_session"
        )
        csrf_token = generate_csrf_token_for_user(auth_context)
        
        client = TestClient(app_with_full_security)
        
        # Logout with valid CSRF token should succeed
        response = client.post(
            "/auth/logout",
            json={},
            headers={"X-CSRF-Token": csrf_token}
        )
        assert response.status_code == 200
    
    def test_input_validation_on_api_endpoint(self, app_with_full_security):
        """Test input validation on API endpoints."""
        client = TestClient(app_with_full_security)
        
        # Request with dangerous content should be blocked
        dangerous_data = {
            "query": "<script>alert('xss')</script>"
        }
        
        response = client.post("/api/voice-to-text", json=dangerous_data)
        assert response.status_code == 400
        
        response_data = response.json()
        assert response_data["error_code"] == "DANGEROUS_BODY_CONTENT"
    
    def test_content_type_validation(self, app_with_full_security):
        """Test content type validation."""
        client = TestClient(app_with_full_security)
        
        # Invalid content type should be rejected
        response = client.post(
            "/api/test",
            data="plain text data",
            headers={"Content-Type": "text/html"}
        )
        assert response.status_code == 400
        
        response_data = response.json()
        assert response_data["error_code"] == "INVALID_CONTENT_TYPE"


class TestRateLimitingWithSecurity:
    """Test rate limiting combined with other security measures."""
    
    @pytest.fixture
    def app_with_custom_rate_limits(self):
        """Create app with custom rate limits for testing."""
        app = FastAPI()
        
        # Mock rate limiter with very low limits for testing
        with patch('services.rate_limiter.rate_limiter') as mock_limiter:
            # Configure mock to simulate rate limit exceeded
            mock_limiter.check_combined_rate_limit = AsyncMock()
            mock_limiter.get_rate_limit_headers = MagicMock(return_value={
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": "1640995200"
            })
            
            app.add_middleware(MockAuthMiddleware)
            app.add_middleware(SecurityMiddleware)
            app.add_middleware(RateLimitMiddleware)
            
            @app.post("/api/test")
            async def test_endpoint():
                return {"message": "success"}
            
            yield app, mock_limiter
    
    def test_rate_limit_with_security_validation(self, app_with_custom_rate_limits):
        """Test that rate limiting works with security validation."""
        app, mock_limiter = app_with_custom_rate_limits
        
        # Configure rate limiter to allow request
        from services.rate_limiter import RateLimitResult
        mock_limiter.check_combined_rate_limit.return_value = RateLimitResult(
            allowed=True,
            remaining=5,
            reset_time=1640995200
        )
        
        client = TestClient(app)
        
        # Valid request should pass both rate limiting and security
        response = client.post("/api/test", json={"message": "hello"})
        assert response.status_code == 200
        assert "X-RateLimit-Remaining" in response.headers
    
    def test_rate_limit_blocks_before_security_validation(self, app_with_custom_rate_limits):
        """Test that rate limiting blocks requests before security validation."""
        app, mock_limiter = app_with_custom_rate_limits
        
        # Configure rate limiter to block request
        mock_limiter.check_combined_rate_limit.side_effect = RateLimitError(
            "Rate limit exceeded",
            retry_after=60
        )
        
        client = TestClient(app)
        
        # Request should be blocked by rate limiting, not security validation
        response = client.post("/api/test", json={"dangerous": "<script>alert('xss')</script>"})
        assert response.status_code == 429
        
        response_data = response.json()
        assert response_data["error_code"] == "RATE_LIMIT_EXCEEDED"


class TestWebSocketSecurityIntegration:
    """Test WebSocket security integration."""
    
    @pytest.mark.asyncio
    async def test_websocket_rate_limiting(self):
        """Test WebSocket rate limiting integration."""
        from routers.websocket import ChatWebSocketHandler
        from services.rate_limiter import check_websocket_rate_limit
        
        handler = ChatWebSocketHandler()
        
        # Mock WebSocket and auth context
        mock_websocket = MagicMock()
        mock_websocket.headers = {"user-agent": "test"}
        mock_websocket.client = MagicMock()
        mock_websocket.client.host = "192.168.1.1"
        
        auth_context = AuthContext(
            user_id="test_user",
            tenant_id="test_tenant",
            session_id="test_session"
        )
        
        # Set up connection metadata
        handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "client_ip": "192.168.1.1"
        }
        
        # Test normal message handling
        message_data = {
            "type": "chat_message",
            "query": "hello world"
        }
        
        # Mock the rate limiting to succeed
        with patch('services.rate_limiter.check_websocket_rate_limit') as mock_check:
            mock_check.return_value = MagicMock(allowed=True, remaining=10)
            
            # Should not raise rate limit error
            try:
                await handler.handle_message(mock_websocket, auth_context.session_id, message_data)
            except RateLimitError:
                pytest.fail("Rate limit error should not be raised for normal usage")
    
    @pytest.mark.asyncio
    async def test_websocket_rate_limit_exceeded(self):
        """Test WebSocket rate limit exceeded handling."""
        from routers.websocket import ChatWebSocketHandler
        
        handler = ChatWebSocketHandler()
        
        # Mock WebSocket
        mock_websocket = MagicMock()
        mock_websocket.headers = {"user-agent": "test"}
        mock_websocket.client = MagicMock()
        mock_websocket.client.host = "192.168.1.1"
        
        auth_context = AuthContext(
            user_id="test_user",
            tenant_id="test_tenant",
            session_id="test_session"
        )
        
        # Set up connection metadata
        handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "client_ip": "192.168.1.1"
        }
        
        message_data = {
            "type": "chat_message",
            "query": "hello world"
        }
        
        # Mock rate limiting to fail
        with patch('services.rate_limiter.check_websocket_rate_limit') as mock_check:
            mock_check.side_effect = RateLimitError(
                "WebSocket rate limit exceeded",
                error_code="WS_RATE_LIMIT_EXCEEDED",
                retry_after=60
            )
            
            # Mock the _send_error_response method
            handler._send_error_response = AsyncMock()
            
            # Handle message should catch rate limit error and send error response
            await handler.handle_message(mock_websocket, auth_context.session_id, message_data)
            
            # Verify error response was sent
            handler._send_error_response.assert_called_once()
            
            # Check that the error passed to _send_error_response is a RateLimitError
            call_args = handler._send_error_response.call_args
            error_arg = call_args[0][1]  # Second argument (first is websocket)
            assert isinstance(error_arg, RateLimitError)
            assert error_arg.error_code == "WS_RATE_LIMIT_EXCEEDED"


class TestSecurityErrorHandling:
    """Test security error handling and responses."""
    
    @pytest.fixture
    def app_with_error_handling(self):
        """Create app with error handling for security tests."""
        app = FastAPI()
        
        app.add_middleware(SecurityMiddleware)
        
        @app.post("/test")
        async def test_endpoint():
            return {"message": "success"}
        
        return app
    
    def test_validation_error_response_format(self, app_with_error_handling):
        """Test validation error response format."""
        client = TestClient(app_with_error_handling)
        
        # Send request with dangerous content
        dangerous_data = {
            "message": "'; DROP TABLE users; --"
        }
        
        response = client.post("/test", json=dangerous_data)
        assert response.status_code == 400
        
        response_data = response.json()
        
        # Check error response structure
        assert "error_code" in response_data
        assert "message" in response_data
        assert "user_message" in response_data
        assert "timestamp" in response_data
        assert "category" in response_data
        assert "severity" in response_data
        
        assert response_data["error_code"] == "DANGEROUS_BODY_CONTENT"
        assert response_data["category"] == "validation"
    
    def test_authorization_error_response_format(self, app_with_error_handling):
        """Test authorization error response format."""
        app = FastAPI()
        
        app.add_middleware(MockAuthMiddleware)
        app.add_middleware(SecurityMiddleware)
        
        @app.post("/auth/logout")
        async def logout():
            return {"message": "logout"}
        
        client = TestClient(app)
        
        # Send request without CSRF token
        response = client.post("/auth/logout", json={})
        assert response.status_code == 403
        
        response_data = response.json()
        
        # Check error response structure
        assert response_data["error_code"] == "CSRF_TOKEN_MISSING"
        assert response_data["category"] == "authorization"
        assert "user_message" in response_data


class TestSecurityPerformance:
    """Test security middleware performance impact."""
    
    def test_security_middleware_performance(self):
        """Test that security middleware doesn't significantly impact performance."""
        import time
        
        app = FastAPI()
        app.add_middleware(SecurityMiddleware)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "success"}
        
        client = TestClient(app)
        
        # Measure response time with security middleware
        start_time = time.time()
        for _ in range(10):
            response = client.get("/test")
            assert response.status_code == 200
        end_time = time.time()
        
        avg_time_with_security = (end_time - start_time) / 10
        
        # Should complete requests reasonably quickly (under 100ms each)
        assert avg_time_with_security < 0.1
    
    def test_pattern_matching_performance(self):
        """Test dangerous pattern matching performance."""
        from middleware.security_middleware import SecurityMiddleware
        
        middleware = SecurityMiddleware(None)
        
        # Test with various input sizes
        test_inputs = [
            "short text",
            "medium length text with some normal content here",
            "very long text " * 100,  # 1400+ characters
            "extremely long text " * 1000  # 19000+ characters
        ]
        
        import time
        
        for test_input in test_inputs:
            start_time = time.time()
            
            # Run pattern matching multiple times
            for _ in range(100):
                middleware._contains_dangerous_patterns(test_input)
            
            end_time = time.time()
            avg_time = (end_time - start_time) / 100
            
            # Pattern matching should be fast (under 1ms per check)
            assert avg_time < 0.001, f"Pattern matching too slow for input length {len(test_input)}"


class TestSecurityConfiguration:
    """Test security configuration and customization."""
    
    def test_csrf_protected_paths_configuration(self):
        """Test CSRF protected paths configuration."""
        from middleware.security_middleware import SecurityMiddleware
        
        middleware = SecurityMiddleware(None)
        
        # Mock request for different paths
        mock_request = MagicMock()
        
        # Test CSRF protected paths
        protected_paths = ["/auth/logout", "/api/voice-to-text", "/cache/invalidate"]
        
        for path in protected_paths:
            mock_request.method = "POST"
            mock_request.url = MagicMock()
            mock_request.url.path = path
            
            assert middleware._requires_csrf_protection(mock_request) == True
        
        # Test non-protected paths
        non_protected_paths = ["/auth/login", "/api/test", "/health"]
        
        for path in non_protected_paths:
            mock_request.method = "POST"
            mock_request.url = MagicMock()
            mock_request.url.path = path
            
            assert middleware._requires_csrf_protection(mock_request) == False
    
    def test_allowed_content_types_configuration(self):
        """Test allowed content types configuration."""
        from middleware.security_middleware import SecurityMiddleware
        
        middleware = SecurityMiddleware(None)
        
        # Test voice endpoint allows audio content types
        mock_request = MagicMock()
        mock_request.method = "POST"
        mock_request.url = MagicMock()
        mock_request.url.path = "/api/voice-to-text"
        mock_request.headers = {"content-type": "audio/webm"}
        
        # Should not raise exception
        middleware._validate_content_type(mock_request)
        
        # Test that non-audio content type is rejected for voice endpoint
        mock_request.headers = {"content-type": "text/html"}
        
        with pytest.raises(ValidationError) as exc_info:
            middleware._validate_content_type(mock_request)
        
        assert exc_info.value.error_code == "INVALID_CONTENT_TYPE"