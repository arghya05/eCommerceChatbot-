"""
Integration tests for WebSocket chat handler.
"""
import json
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from fastapi.websockets import WebSocketState

from backend.main import app
from backend.routers.websocket import ChatWebSocketHandler, websocket_handler
from backend.models.auth import AuthContext
from backend.models.product import Product
from backend.langgraph_flow import GraphStep


class MockWebSocket:
    """Mock WebSocket for testing."""
    
    def __init__(self):
        self.client_state = WebSocketState.CONNECTED
        self.headers = {"user-agent": "test-client"}
        self.client = MagicMock()
        self.client.host = "127.0.0.1"
        self.sent_messages = []
        self.received_messages = []
        self.closed = False
        self.close_code = None
        self.close_reason = None
    
    async def accept(self):
        """Mock accept method."""
        pass
    
    async def close(self, code: int = 1000, reason: str = ""):
        """Mock close method."""
        self.closed = True
        self.close_code = code
        self.close_reason = reason
        self.client_state = WebSocketState.DISCONNECTED
    
    async def send_text(self, data: str):
        """Mock send_text method."""
        if self.client_state != WebSocketState.CONNECTED:
            raise RuntimeError("WebSocket is not connected")
        self.sent_messages.append(data)
    
    async def receive_text(self) -> str:
        """Mock receive_text method."""
        if self.received_messages:
            return self.received_messages.pop(0)
        raise asyncio.TimeoutError("No messages to receive")
    
    def add_received_message(self, message: str):
        """Add a message to be received."""
        self.received_messages.append(message)


@pytest.fixture
def mock_websocket():
    """Create a mock WebSocket for testing."""
    return MockWebSocket()


@pytest.fixture
def auth_context():
    """Create a test auth context."""
    return AuthContext(
        user_id="test_user_123",
        tenant_id="test_tenant_abc",
        session_id="test_session_xyz"
    )


@pytest.fixture
def websocket_handler_instance():
    """Create a fresh WebSocket handler instance for testing."""
    return ChatWebSocketHandler()


@pytest.fixture
def sample_products():
    """Create sample products for testing."""
    return [
        Product(
            id="prod_1",
            name="Red Dress",
            description="Beautiful red evening dress",
            image_url="https://example.com/dress1.jpg",
            size=["S", "M", "L"],
            color=["Red"],
            style="Evening",
            relevance_score=0.95
        ),
        Product(
            id="prod_2",
            name="Blue Shirt",
            description="Casual blue cotton shirt",
            image_url="https://example.com/shirt1.jpg",
            size=["M", "L", "XL"],
            color=["Blue"],
            style="Casual",
            relevance_score=0.87
        )
    ]


class TestChatWebSocketHandler:
    """Test cases for ChatWebSocketHandler."""
    
    @pytest.mark.asyncio
    async def test_connect_with_valid_session(self, websocket_handler_instance, mock_websocket, auth_context):
        """Test WebSocket connection with valid session."""
        with patch('backend.routers.websocket.session_manager') as mock_session_manager:
            # Mock the async method properly
            mock_session_manager.validate_session = AsyncMock(return_value=auth_context)
            
            result = await websocket_handler_instance.connect(mock_websocket, "valid_session_id")
            
            assert result == auth_context
            assert not mock_websocket.closed
            assert auth_context.session_id in websocket_handler_instance.active_connections
            assert len(mock_websocket.sent_messages) == 1
            
            # Check connection confirmation message
            sent_message = json.loads(mock_websocket.sent_messages[0])
            assert sent_message["type"] == "connection_established"
            assert sent_message["user_id"] == auth_context.user_id
            assert sent_message["tenant_id"] == auth_context.tenant_id
    
    @pytest.mark.asyncio
    async def test_connect_with_invalid_session(self, websocket_handler_instance, mock_websocket):
        """Test WebSocket connection with invalid session."""
        with patch('backend.routers.websocket.session_manager') as mock_session_manager:
            # Mock the async method properly
            mock_session_manager.validate_session = AsyncMock(return_value=None)
            
            result = await websocket_handler_instance.connect(mock_websocket, "invalid_session_id")
            
            assert result is None
            assert mock_websocket.closed
            assert mock_websocket.close_code == 1008
            assert mock_websocket.close_reason == "Invalid session"
    
    @pytest.mark.asyncio
    async def test_connect_without_session(self, websocket_handler_instance, mock_websocket):
        """Test WebSocket connection without session cookie."""
        result = await websocket_handler_instance.connect(mock_websocket, None)
        
        assert result is None
        assert mock_websocket.closed
        assert mock_websocket.close_code == 1008
        assert mock_websocket.close_reason == "Authentication required"
    
    @pytest.mark.asyncio
    async def test_disconnect_cleanup(self, websocket_handler_instance, mock_websocket, auth_context):
        """Test WebSocket disconnection cleanup."""
        # First connect
        with patch('backend.routers.websocket.session_manager') as mock_session_manager:
            # Mock the async method properly
            mock_session_manager.validate_session = AsyncMock(return_value=auth_context)
            await websocket_handler_instance.connect(mock_websocket, "valid_session_id")
        
        # Verify connection exists
        assert auth_context.session_id in websocket_handler_instance.active_connections
        assert auth_context.session_id in websocket_handler_instance.connection_metadata
        
        # Disconnect
        await websocket_handler_instance.disconnect(auth_context.session_id)
        
        # Verify cleanup
        assert auth_context.session_id not in websocket_handler_instance.active_connections
        assert auth_context.session_id not in websocket_handler_instance.connection_metadata
        assert auth_context.session_id not in websocket_handler_instance.message_history
    
    @pytest.mark.asyncio
    async def test_handle_chat_message(self, websocket_handler_instance, mock_websocket, auth_context, sample_products):
        """Test handling chat message with streaming response."""
        # Setup connection
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-client"
        }
        websocket_handler_instance.message_history[auth_context.session_id] = []
        
        # Mock orchestrator
        mock_steps = [
            GraphStep(
                step_type="thinking",
                message="Understanding your request...",
                conversation_id="conv_123",
                is_final=False,
                metadata={"node": "query_understanding"}
            ),
            GraphStep(
                step_type="searching",
                message="Searching for products...",
                conversation_id="conv_123",
                is_final=False,
                metadata={"node": "retrieve"}
            ),
            GraphStep(
                step_type="responding",
                message="Here are my recommendations:",
                products=sample_products,
                conversation_id="conv_123",
                is_final=True,
                metadata={"node": "answer"}
            )
        ]
        
        async def mock_process_query(*args, **kwargs):
            for step in mock_steps:
                yield step
        
        websocket_handler_instance.orchestrator.process_query = mock_process_query
        
        # Test message handling
        message_data = {
            "type": "chat_message",
            "query": "I'm looking for a red dress",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler_instance.handle_message(mock_websocket, auth_context.session_id, message_data)
        
        # Verify responses were sent
        assert len(mock_websocket.sent_messages) == 3
        
        # Check first response (thinking)
        response1 = json.loads(mock_websocket.sent_messages[0])
        assert response1["type"] == "chat_response"
        assert response1["step_type"] == "thinking"
        assert response1["message"] == "Understanding your request..."
        assert response1["is_final"] is False
        
        # Check final response (with products)
        response3 = json.loads(mock_websocket.sent_messages[2])
        assert response3["type"] == "chat_response"
        assert response3["step_type"] == "responding"
        assert response3["is_final"] is True
        assert "products" in response3
        assert len(response3["products"]) == 2
        assert response3["products"][0]["name"] == "Red Dress"
    
    @pytest.mark.asyncio
    async def test_handle_clarification_response(self, websocket_handler_instance, mock_websocket, auth_context, sample_products):
        """Test handling clarification response."""
        # Setup connection
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-client"
        }
        websocket_handler_instance.message_history[auth_context.session_id] = []
        
        # Mock orchestrator
        mock_steps = [
            GraphStep(
                step_type="responding",
                message="Based on your clarification, here are perfect matches:",
                products=sample_products[:1],  # Only one product
                conversation_id="conv_123",
                is_final=True,
                metadata={"node": "answer"}
            )
        ]
        
        async def mock_process_query(*args, **kwargs):
            for step in mock_steps:
                yield step
        
        websocket_handler_instance.orchestrator.process_query = mock_process_query
        
        # Test clarification response
        message_data = {
            "type": "clarification_response",
            "original_query": "I need something nice",
            "clarification": "for a wedding",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler_instance.handle_message(mock_websocket, auth_context.session_id, message_data)
        
        # Verify response was sent
        assert len(mock_websocket.sent_messages) == 1
        
        response = json.loads(mock_websocket.sent_messages[0])
        assert response["type"] == "chat_response"
        assert response["step_type"] == "responding"
        assert response["is_final"] is True
        assert len(response["products"]) == 1
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self, websocket_handler_instance, mock_websocket, auth_context):
        """Test rate limiting functionality."""
        # Setup connection
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-client"
        }
        
        # Fill up rate limit
        websocket_handler_instance.message_history[auth_context.session_id] = [
            datetime.utcnow().timestamp() for _ in range(30)
        ]
        
        # Try to send message (should be rate limited)
        message_data = {
            "type": "chat_message",
            "query": "test message"
        }
        
        await websocket_handler_instance.handle_message(mock_websocket, auth_context.session_id, message_data)
        
        # Should receive rate limit error
        assert len(mock_websocket.sent_messages) == 1
        error_response = json.loads(mock_websocket.sent_messages[0])
        assert error_response["type"] == "error"
        assert error_response["error_code"] == "RATE_LIMIT_EXCEEDED"
    
    @pytest.mark.asyncio
    async def test_invalid_message_format(self, websocket_handler_instance, mock_websocket, auth_context):
        """Test handling of invalid message formats."""
        # Setup connection
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-client"
        }
        websocket_handler_instance.message_history[auth_context.session_id] = []
        
        # Test invalid message (missing required fields)
        message_data = {
            "type": "chat_message"
            # Missing "query" field
        }
        
        await websocket_handler_instance.handle_message(mock_websocket, auth_context.session_id, message_data)
        
        # Should receive validation error
        assert len(mock_websocket.sent_messages) == 1
        error_response = json.loads(mock_websocket.sent_messages[0])
        assert error_response["type"] == "error"
        assert error_response["error_code"] == "INVALID_MESSAGE_FORMAT"
    
    @pytest.mark.asyncio
    async def test_unknown_message_type(self, websocket_handler_instance, mock_websocket, auth_context):
        """Test handling of unknown message types."""
        # Setup connection
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-client"
        }
        websocket_handler_instance.message_history[auth_context.session_id] = []
        
        # Test unknown message type
        message_data = {
            "type": "unknown_type",
            "data": "some data"
        }
        
        await websocket_handler_instance.handle_message(mock_websocket, auth_context.session_id, message_data)
        
        # Should receive unknown type error
        assert len(mock_websocket.sent_messages) == 1
        error_response = json.loads(mock_websocket.sent_messages[0])
        assert error_response["type"] == "error"
        assert error_response["error_code"] == "UNKNOWN_MESSAGE_TYPE"
    
    def test_rate_limit_check(self, websocket_handler_instance):
        """Test rate limit checking logic."""
        session_id = "test_session"
        
        # Should allow messages initially
        for i in range(29):
            assert websocket_handler_instance._check_rate_limit(session_id) is True
        
        # 30th message should still be allowed
        assert websocket_handler_instance._check_rate_limit(session_id) is True
        
        # 31st message should be blocked
        assert websocket_handler_instance._check_rate_limit(session_id) is False
    
    def test_message_validation(self, websocket_handler_instance):
        """Test message validation logic."""
        # Valid chat message
        assert websocket_handler_instance._validate_message({
            "type": "chat_message",
            "query": "test query"
        }) is True
        
        # Valid clarification response
        assert websocket_handler_instance._validate_message({
            "type": "clarification_response",
            "original_query": "test",
            "clarification": "clarification",
            "conversation_id": "conv_123"
        }) is True
        
        # Invalid: missing type
        assert websocket_handler_instance._validate_message({
            "query": "test"
        }) is False
        
        # Invalid: missing required fields
        assert websocket_handler_instance._validate_message({
            "type": "chat_message"
        }) is False
        
        # Invalid: not a dict
        assert websocket_handler_instance._validate_message("not a dict") is False
    
    def test_get_active_connections_count(self, websocket_handler_instance, auth_context):
        """Test getting active connections count."""
        assert websocket_handler_instance.get_active_connections_count() == 0
        
        # Add a connection
        websocket_handler_instance.active_connections[auth_context.session_id] = MagicMock()
        assert websocket_handler_instance.get_active_connections_count() == 1
    
    def test_get_connections_by_tenant(self, websocket_handler_instance, auth_context):
        """Test getting connections by tenant."""
        assert websocket_handler_instance.get_connections_by_tenant("test_tenant_abc") == 0
        
        # Add connection metadata
        websocket_handler_instance.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context
        }
        
        assert websocket_handler_instance.get_connections_by_tenant("test_tenant_abc") == 1
        assert websocket_handler_instance.get_connections_by_tenant("other_tenant") == 0


class TestWebSocketEndpoint:
    """Test cases for WebSocket endpoint integration."""
    
    def test_websocket_stats_endpoint(self):
        """Test WebSocket statistics endpoint."""
        with TestClient(app) as client:
            response = client.get("/ws/stats")
            assert response.status_code == 200
            
            data = response.json()
            assert "active_connections" in data
            assert "connections_by_tenant" in data
            assert isinstance(data["active_connections"], int)
            assert isinstance(data["connections_by_tenant"], dict)


@pytest.mark.asyncio
async def test_websocket_endpoint_integration():
    """Integration test for WebSocket endpoint with mocked dependencies."""
    # This test would require more complex setup with actual WebSocket client
    # For now, we test the handler logic which is the core functionality
    pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])