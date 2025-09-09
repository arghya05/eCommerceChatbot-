"""
End-to-end tests for clarification question handling.

This module tests the complete clarification flow from WebSocket message
to LangGraph execution and back to the client.
"""

import pytest
import json
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from backend.routers.websocket import ChatWebSocketHandler
from backend.models.auth import AuthContext
from backend.models.product import Product
from backend.langgraph_flow import GraphStep


class TestClarificationE2E:
    """End-to-end tests for clarification question handling."""
    
    @pytest.fixture
    def auth_context(self):
        """Create test authentication context."""
        return AuthContext(
            user_id="test_user_123",
            tenant_id="test_tenant_456",
            session_id="test_session_789"
        )
    
    @pytest.fixture
    def sample_products(self):
        """Create sample products for testing."""
        return [
            Product(
                id="prod_1",
                name="Red Evening Dress",
                description="Elegant red dress perfect for formal occasions",
                image_url="https://example.com/red-dress.jpg",
                size=["S", "M", "L"],
                color=["red"],
                style="formal"
            ),
            Product(
                id="prod_2", 
                name="Blue Cocktail Dress",
                description="Stylish blue dress for parties and events",
                image_url="https://example.com/blue-dress.jpg",
                size=["M", "L", "XL"],
                color=["blue"],
                style="cocktail"
            )
        ]
    
    @pytest.fixture
    def websocket_handler(self):
        """Create WebSocket handler with mocked dependencies."""
        handler = ChatWebSocketHandler()
        
        # Mock the orchestrator
        handler.orchestrator = MagicMock()
        
        # Mock the internal _send_message method
        handler._send_message = AsyncMock()
        
        return handler
    
    @pytest.fixture
    def mock_websocket(self):
        """Create mock WebSocket connection."""
        websocket = AsyncMock()
        websocket.send_text = AsyncMock()
        return websocket
    
    @pytest.mark.asyncio
    async def test_complete_clarification_flow(self, websocket_handler, mock_websocket, auth_context, sample_products):
        """Test the complete clarification flow from ambiguous query to final response."""
        
        # Setup connection metadata
        websocket_handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-agent"
        }
        
        # Mock the orchestrator to simulate clarification flow
        class MockAsyncIterator:
            def __init__(self, items):
                self.items = items
                self.index = 0
            
            def __aiter__(self):
                return self
            
            async def __anext__(self):
                if self.index >= len(self.items):
                    raise StopAsyncIteration
                item = self.items[self.index]
                self.index += 1
                return item
        
        def mock_process_query_initial(*args, **kwargs):
            """Mock initial query processing that requires clarification."""
            return MockAsyncIterator([
                GraphStep(
                    step_type="thinking",
                    message="Understanding your request...",
                    conversation_id="conv_123",
                    metadata={"node": "query_understanding"}
                ),
                GraphStep(
                    step_type="clarifying",
                    message="What type of occasion are you shopping for?",
                    conversation_id="conv_123",
                    metadata={
                        "node": "clarify",
                        "options": ["Wedding", "Business meeting", "Casual outing", "Party"]
                    }
                )
            ])
        
        def mock_process_query_with_clarification(*args, **kwargs):
            """Mock query processing with clarification provided."""
            return MockAsyncIterator([
                GraphStep(
                    step_type="searching",
                    message="Searching with your additional details...",
                    conversation_id="conv_123",
                    metadata={"node": "retrieve"}
                ),
                GraphStep(
                    step_type="responding",
                    message="Based on your clarification, here are perfect matches for a wedding:",
                    products=sample_products[:1],  # Only one product for wedding
                    conversation_id="conv_123",
                    is_final=True,
                    metadata={"node": "answer"}
                )
            ])
        
        # Step 1: Initial ambiguous query
        websocket_handler.orchestrator.process_query = mock_process_query_initial
        
        initial_message = {
            "type": "chat_message",
            "query": "I need something nice",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, initial_message)
        
        # Verify clarification question was sent
        assert websocket_handler._send_message.call_count == 2  # thinking + clarifying
        
        # Get the clarification message
        clarification_call = websocket_handler._send_message.call_args_list[1]
        clarification_data = clarification_call[0][1]  # Second argument is the data dict
        
        assert clarification_data["type"] == "chat_response"
        assert clarification_data["step_type"] == "clarifying"
        assert clarification_data["message"] == "What type of occasion are you shopping for?"
        assert "Wedding" in clarification_data["metadata"]["options"]
        
        # Step 2: User provides clarification
        websocket_handler._send_message.reset_mock()
        websocket_handler.orchestrator.process_query = mock_process_query_with_clarification
        
        clarification_response = {
            "type": "clarification_response",
            "original_query": "I need something nice",
            "clarification": "for a wedding",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, clarification_response)
        
        # Verify final response with products
        assert websocket_handler._send_message.call_count == 2  # searching + responding
        
        # Get the final response
        final_call = websocket_handler._send_message.call_args_list[1]
        final_data = final_call[0][1]  # Second argument is the data dict
        
        assert final_data["type"] == "chat_response"
        assert final_data["step_type"] == "responding"
        assert final_data["is_final"] is True
        assert "wedding" in final_data["message"]
        assert len(final_data["products"]) == 1
        assert final_data["products"][0]["name"] == "Red Evening Dress"
    
    @pytest.mark.asyncio
    async def test_clarification_with_custom_response(self, websocket_handler, mock_websocket, auth_context, sample_products):
        """Test clarification flow with custom user response instead of predefined options."""
        
        # Setup connection metadata
        websocket_handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-agent"
        }
        
        # Mock orchestrator for custom clarification response
        class MockAsyncIterator:
            def __init__(self, items):
                self.items = items
                self.index = 0
            
            def __aiter__(self):
                return self
            
            async def __anext__(self):
                if self.index >= len(self.items):
                    raise StopAsyncIteration
                item = self.items[self.index]
                self.index += 1
                return item
        
        def mock_process_query_custom(*args, **kwargs):
            """Mock query processing with custom clarification."""
            user_clarification = kwargs.get('user_clarification', '')
            
            if "anniversary dinner" in user_clarification:
                return MockAsyncIterator([
                    GraphStep(
                        step_type="responding",
                        message="Perfect! For an anniversary dinner, I recommend these elegant options:",
                        products=sample_products,
                        conversation_id="conv_123",
                        is_final=True,
                        metadata={"node": "answer"}
                    )
                ])
            return MockAsyncIterator([])
        
        websocket_handler.orchestrator.process_query = mock_process_query_custom
        
        # User provides custom clarification
        clarification_response = {
            "type": "clarification_response",
            "original_query": "I need something special",
            "clarification": "for our anniversary dinner at a fancy restaurant",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, clarification_response)
        
        # Verify response includes custom clarification context
        assert websocket_handler._send_message.call_count == 1
        
        response_call = websocket_handler._send_message.call_args_list[0]
        response_data = response_call[0][1]  # Second argument is the data dict
        
        assert response_data["type"] == "chat_response"
        assert response_data["step_type"] == "responding"
        assert "anniversary dinner" in response_data["message"]
        assert len(response_data["products"]) == 2
    
    @pytest.mark.asyncio
    async def test_clarification_error_handling(self, websocket_handler, mock_websocket, auth_context):
        """Test error handling in clarification flow."""
        
        # Setup connection metadata
        websocket_handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-agent"
        }
        
        # Test missing required fields
        invalid_clarification = {
            "type": "clarification_response",
            "original_query": "test query",
            # Missing clarification and conversation_id
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, invalid_clarification)
        
        # Verify error response
        assert websocket_handler._send_message.call_count == 1
        
        error_call = websocket_handler._send_message.call_args_list[0]
        error_data = error_call[0][1]  # Second argument is the data dict
        
        assert error_data["type"] == "error"
        assert error_data["error_code"] == "INVALID_MESSAGE_FORMAT"
        assert "Invalid message format" in error_data["message"]
    
    @pytest.mark.asyncio
    async def test_clarification_rate_limiting(self, websocket_handler, mock_websocket, auth_context):
        """Test rate limiting during clarification flow."""
        
        # Setup connection metadata
        websocket_handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-agent"
        }
        
        # Mock rate limiting to return False
        websocket_handler._check_rate_limit = MagicMock(return_value=False)
        
        clarification_response = {
            "type": "clarification_response",
            "original_query": "test query",
            "clarification": "test clarification",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, clarification_response)
        
        # Verify rate limit error
        assert websocket_handler._send_message.call_count == 1
        
        error_call = websocket_handler._send_message.call_args_list[0]
        error_data = error_call[0][1]  # Second argument is the data dict
        
        assert error_data["type"] == "error"
        assert error_data["error_code"] == "RATE_LIMIT_EXCEEDED"
    
    @pytest.mark.asyncio
    async def test_clarification_orchestrator_error(self, websocket_handler, mock_websocket, auth_context):
        """Test handling of orchestrator errors during clarification processing."""
        
        # Setup connection metadata
        websocket_handler.connection_metadata[auth_context.session_id] = {
            "auth_context": auth_context,
            "connected_at": datetime.utcnow(),
            "client_ip": "127.0.0.1",
            "user_agent": "test-agent"
        }
        
        # Mock orchestrator to raise an exception
        def mock_process_query_error(*args, **kwargs):
            """Mock query processing that raises an error."""
            raise Exception("Orchestrator processing failed")
        
        websocket_handler.orchestrator.process_query = mock_process_query_error
        
        clarification_response = {
            "type": "clarification_response",
            "original_query": "test query",
            "clarification": "test clarification",
            "conversation_id": "conv_123"
        }
        
        await websocket_handler.handle_message(mock_websocket, auth_context.session_id, clarification_response)
        
        # Verify error response
        assert websocket_handler._send_message.call_count == 1
        
        error_call = websocket_handler._send_message.call_args_list[0]
        error_data = error_call[0][1]  # Second argument is the data dict
        
        assert error_data["type"] == "error"
        assert error_data["error_code"] == "CLARIFICATION_ERROR"
        assert "Failed to process clarification" in error_data["message"]