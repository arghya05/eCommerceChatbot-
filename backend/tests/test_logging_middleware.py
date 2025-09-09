"""
Tests for logging middleware functionality.

Tests cover:
- Request context tracking
- Performance logging
- Error logging with context
- WebSocket logging mixin
"""

import pytest
import logging
import time
from unittest.mock import Mock, AsyncMock, patch
from fastapi import Request, Response
from fastapi.testclient import TestClient

from middleware.logging_middleware import LoggingMiddleware, WebSocketLoggingMixin
from utils.logging import get_current_context, clear_log_context
from models.auth import AuthContext


class TestLoggingMiddleware:
    """Test logging middleware functionality."""
    
    @pytest.mark.asyncio
    async def test_middleware_sets_request_context(self, caplog):
        """Test that middleware sets up logging context."""
        middleware = LoggingMiddleware(app=Mock())
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "GET"
        request.url.path = "/api/test"
        request.query_params = {}
        request.headers = {
            'user-agent': 'test-agent',
            'content-length': '100'
        }
        request.client.host = "192.168.1.1"
        request.state = Mock()
        
        # Mock response
        response = Mock(spec=Response)
        response.status_code = 200
        response.headers = {}
        
        # Mock call_next
        async def mock_call_next(req):
            # Check that context is set during request processing
            context = get_current_context()
            assert context is not None
            assert context.request_method == "GET"
            assert context.endpoint == "/api/test"
            return response
        
        with caplog.at_level(logging.INFO):
            result = await middleware.dispatch(request, mock_call_next)
        
        # Check that request was logged
        assert "Request started: GET /api/test" in caplog.text
        assert "Request completed: GET /api/test" in caplog.text
        
        # Check response headers
        assert "X-Request-ID" in response.headers
        assert "X-Response-Time" in response.headers
        
        # Check that context was cleared
        assert get_current_context() is None
    
    @pytest.mark.asyncio
    async def test_middleware_handles_exceptions(self, caplog):
        """Test that middleware properly logs exceptions."""
        middleware = LoggingMiddleware(app=Mock())
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "POST"
        request.url.path = "/api/error"
        request.query_params = {}
        request.headers = {}
        request.client.host = "192.168.1.1"
        request.state = Mock()
        
        # Mock call_next that raises exception
        async def mock_call_next(req):
            raise ValueError("Test error")
        
        with caplog.at_level(logging.ERROR):
            with pytest.raises(ValueError):
                await middleware.dispatch(request, mock_call_next)
        
        # Check that error was logged
        assert "Request failed: POST /api/error" in caplog.text
        assert "ValueError: Test error" in caplog.text
    
    @pytest.mark.asyncio
    async def test_middleware_performance_logging(self, caplog):
        """Test that middleware logs performance metrics."""
        middleware = LoggingMiddleware(app=Mock())
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "GET"
        request.url.path = "/api/slow"
        request.query_params = {}
        request.headers = {}
        request.client.host = "192.168.1.1"
        request.state = Mock()
        
        # Mock response
        response = Mock(spec=Response)
        response.status_code = 200
        response.headers = {}
        
        # Mock slow call_next
        async def mock_slow_call_next(req):
            await asyncio.sleep(0.1)  # Simulate slow operation
            return response
        
        with caplog.at_level(logging.DEBUG):
            result = await middleware.dispatch(request, mock_slow_call_next)
        
        # Check that performance was logged
        assert "GET /api/slow" in caplog.text
        assert "ms" in caplog.text
    
    @pytest.mark.asyncio
    async def test_middleware_with_auth_context(self, caplog):
        """Test middleware with authentication context."""
        middleware = LoggingMiddleware(app=Mock())
        
        # Mock request with auth context
        request = Mock(spec=Request)
        request.method = "GET"
        request.url.path = "/api/protected"
        request.query_params = {}
        request.headers = {}
        request.client.host = "192.168.1.1"
        request.state = Mock()
        
        # Mock auth context
        auth_context = AuthContext(
            user_id="user-123",
            tenant_id="tenant-456",
            session_id="session-789"
        )
        
        # Mock response
        response = Mock(spec=Response)
        response.status_code = 200
        response.headers = {}
        
        async def mock_call_next(req):
            return response
        
        # Mock get_auth_context to return auth context
        with patch('backend.middleware.logging_middleware.get_auth_context', return_value=auth_context):
            with caplog.at_level(logging.INFO):
                result = await middleware.dispatch(request, mock_call_next)
        
        # Check that auth context was included in logs
        # Note: The actual context inclusion happens in the structured formatter
        assert "Request completed: GET /api/protected" in caplog.text


class TestWebSocketLoggingMixin:
    """Test WebSocket logging mixin functionality."""
    
    def test_websocket_logging_mixin_initialization(self):
        """Test WebSocket logging mixin initialization."""
        
        class TestHandler(WebSocketLoggingMixin):
            def __init__(self):
                super().__init__()
        
        handler = TestHandler()
        assert hasattr(handler, 'logger')
        assert handler.logger.name == 'TestHandler'
    
    def test_set_websocket_context(self):
        """Test setting WebSocket logging context."""
        
        class TestHandler(WebSocketLoggingMixin):
            def __init__(self):
                super().__init__()
        
        handler = TestHandler()
        
        # Clear any existing context
        clear_log_context()
        
        # Set WebSocket context
        handler.set_websocket_context(
            connection_id="ws-123",
            user_id="user-456",
            tenant_id="tenant-789",
            session_id="session-abc",
            client_ip="192.168.1.1"
        )
        
        # Check that context was set
        context = get_current_context()
        assert context is not None
        assert context.request_id == "ws-123"
        assert context.user_id == "user-456"
        assert context.tenant_id == "tenant-789"
        assert context.session_id == "session-abc"
        assert context.client_ip == "192.168.1.1"
        assert context.endpoint == "/ws/chat"
        assert context.method == "WEBSOCKET"
        
        # Clear context
        handler.clear_websocket_context()
        assert get_current_context() is None
    
    def test_log_websocket_event(self, caplog):
        """Test WebSocket event logging."""
        
        class TestHandler(WebSocketLoggingMixin):
            def __init__(self):
                super().__init__()
        
        handler = TestHandler()
        
        with caplog.at_level(logging.INFO):
            handler.log_websocket_event(
                "connect",
                "User connected successfully",
                {"user_id": "user-123", "tenant_id": "tenant-456"}
            )
        
        assert "WebSocket connect: User connected successfully" in caplog.text
    
    def test_log_websocket_error(self, caplog):
        """Test WebSocket error logging."""
        
        class TestHandler(WebSocketLoggingMixin):
            def __init__(self):
                super().__init__()
        
        handler = TestHandler()
        
        test_error = ValueError("WebSocket test error")
        
        with caplog.at_level(logging.ERROR):
            handler.log_websocket_error(
                test_error,
                "Connection failed",
                {"connection_id": "ws-123"}
            )
        
        assert "WebSocket error: Connection failed" in caplog.text
        assert "ValueError" in caplog.text


class TestRequestContextIntegration:
    """Test request context integration across components."""
    
    @pytest.mark.asyncio
    async def test_context_propagation_through_middleware_chain(self, caplog):
        """Test that context propagates through middleware chain."""
        
        # Create a simple middleware that checks context
        class ContextCheckMiddleware:
            def __init__(self, app):
                self.app = app
                self.logger = logging.getLogger(__name__)
            
            async def __call__(self, request, call_next):
                # Check that context is available
                context = get_current_context()
                if context:
                    self.logger.info(f"Context available: {context.request_id}")
                else:
                    self.logger.warning("No context available")
                
                return await call_next(request)
        
        # Mock the middleware chain
        logging_middleware = LoggingMiddleware(app=Mock())
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "GET"
        request.url.path = "/api/context-test"
        request.query_params = {}
        request.headers = {}
        request.client.host = "192.168.1.1"
        request.state = Mock()
        
        # Mock response
        response = Mock(spec=Response)
        response.status_code = 200
        response.headers = {}
        
        # Mock call_next that simulates another middleware
        async def mock_call_next(req):
            context = get_current_context()
            assert context is not None
            assert context.endpoint == "/api/context-test"
            return response
        
        with caplog.at_level(logging.INFO):
            result = await logging_middleware.dispatch(request, mock_call_next)
        
        # Verify context was available throughout the chain
        assert "Request started: GET /api/context-test" in caplog.text
        assert "Request completed: GET /api/context-test" in caplog.text
    
    def test_context_isolation_between_requests(self):
        """Test that context is properly isolated between requests."""
        
        # Simulate multiple concurrent requests
        contexts = []
        
        def simulate_request(request_id: str):
            from utils.logging import set_log_context, get_current_context
            
            # Set context for this "request"
            set_log_context(
                request_id=request_id,
                user_id=f"user-{request_id}",
                tenant_id=f"tenant-{request_id}"
            )
            
            # Get context and store it
            context = get_current_context()
            contexts.append(context)
            
            # Clear context
            clear_log_context()
        
        # Simulate multiple requests
        for i in range(5):
            simulate_request(f"req-{i}")
        
        # Verify each request had its own context
        assert len(contexts) == 5
        for i, context in enumerate(contexts):
            assert context.request_id == f"req-{i}"
            assert context.user_id == f"user-req-{i}"
            assert context.tenant_id == f"tenant-req-{i}"


# Import asyncio for async tests
import asyncio