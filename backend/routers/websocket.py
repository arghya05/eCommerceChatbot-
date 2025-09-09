"""
WebSocket router for real-time chat streaming.
"""
import json
import logging
import asyncio
from typing import Dict, Optional, Set, List
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Cookie
from fastapi.websockets import WebSocketState
from uvicorn.protocols.utils import ClientDisconnected
from websockets.exceptions import ConnectionClosed, ConnectionClosedOK

from services.session_manager import session_manager
from services.metrics_service import metrics_service
from models.auth import AuthContext
from models.chat import ChatMessage, ChatResponse
from langgraph_flow import LangGraphOrchestrator, GraphStep
from services.openrouter_service import openrouter_service
from services.rag_service import rag_service
from middleware.logging_middleware import WebSocketLoggingMixin
from utils.errors import RateLimitError, ValidationError, ExternalServiceError
from utils.logging import log_error_with_context
from services.rate_limiter import check_websocket_rate_limit

logger = logging.getLogger(__name__)

router = APIRouter()


class ChatWebSocketHandler(WebSocketLoggingMixin):
    """
    WebSocket handler for real-time chat streaming with session validation.
    
    Manages WebSocket connections, validates sessions, and streams LangGraph execution steps.
    """
    
    def __init__(self):
        """Initialize the WebSocket handler."""
        super().__init__()
        
        # Active connections: session_id -> WebSocket
        self.active_connections: Dict[str, WebSocket] = {}
        
        # Connection metadata: session_id -> connection info
        self.connection_metadata: Dict[str, Dict] = {}
        
        # Rate limiting: session_id -> message timestamps
        self.message_history: Dict[str, list] = {}
        
        # Maximum messages per minute per user
        self.max_messages_per_minute = 30
        
        # Initialize LangGraph orchestrator
        self.orchestrator = LangGraphOrchestrator(
            openrouter_service=openrouter_service,
            rag_service=rag_service
        )
        
        logger.info("ChatWebSocketHandler initialized")
    
    async def connect(self, websocket: WebSocket, session_cookie: Optional[str] = None) -> Optional[AuthContext]:
        """
        Handle WebSocket connection with session validation.
        
        Args:
            websocket: WebSocket connection
            session_cookie: Session cookie value
            
        Returns:
            AuthContext if authentication successful, None otherwise
        """
        try:
            # For development: allow unauthenticated connections
            # TODO: Remove this in production and require proper authentication
            if not session_cookie:
                logger.info("WebSocket connection without session cookie - creating demo user")
                # Create a demo auth context for development
                auth_context = AuthContext(
                    user_id="demo_user",
                    tenant_id="demo_tenant", 
                    session_id=f"demo_session_{int(datetime.utcnow().timestamp())}"
                )
            else:
                auth_context = await session_manager.validate_session(session_cookie)
                if not auth_context:
                    logger.warning("WebSocket connection attempted with invalid session - falling back to demo user")
                    auth_context = AuthContext(
                        user_id="demo_user",
                        tenant_id="demo_tenant",
                        session_id=f"demo_session_{int(datetime.utcnow().timestamp())}"
                    )
            
            # Accept the connection
            await websocket.accept()
            
            # Record WebSocket connection metrics
            metrics_service.record_ws_connection(auth_context.user_id, auth_context.tenant_id)
            
            # Store connection
            self.active_connections[auth_context.session_id] = websocket
            client_ip = self._get_client_ip(websocket)
            self.connection_metadata[auth_context.session_id] = {
                "auth_context": auth_context,
                "connected_at": datetime.utcnow(),
                "client_ip": client_ip,
                "user_agent": websocket.headers.get("user-agent", "unknown")
            }
            
            # Initialize message history for rate limiting
            self.message_history[auth_context.session_id] = []
            
            # Set up logging context for WebSocket
            self.set_websocket_context(
                connection_id=f"ws_{auth_context.session_id}",
                user_id=auth_context.user_id,
                tenant_id=auth_context.tenant_id,
                session_id=auth_context.session_id,
                client_ip=client_ip
            )
            
            self.log_websocket_event(
                "connect",
                f"User {auth_context.user_id} connected from {client_ip}",
                {
                    "tenant_id": auth_context.tenant_id,
                    "user_agent": websocket.headers.get("user-agent", "unknown")
                }
            )
            
            # Send connection confirmation
            await self._send_message(websocket, {
                "type": "connection_established",
                "message": "Connected to chat service",
                "user_id": auth_context.user_id,
                "tenant_id": auth_context.tenant_id
            })
            
            return auth_context
            
        except Exception as e:
            logger.error(f"Error during WebSocket connection: {e}", exc_info=True)
            try:
                await websocket.close(code=1011, reason="Internal server error")
            except:
                pass
            return None
    
    async def disconnect(self, session_id: str) -> None:
        """
        Handle WebSocket disconnection cleanup.
        
        Args:
            session_id: Session ID of the disconnecting client
        """
        try:
            # Remove from active connections
            if session_id in self.active_connections:
                del self.active_connections[session_id]
            
            # Clean up metadata
            if session_id in self.connection_metadata:
                metadata = self.connection_metadata[session_id]
                auth_context = metadata["auth_context"]
                
                # Record WebSocket disconnection metrics
                metrics_service.record_ws_disconnection(auth_context.user_id, auth_context.tenant_id)
                
                logger.info(
                    f"WebSocket disconnected for user {auth_context.user_id} "
                    f"in tenant {auth_context.tenant_id}, session {session_id}"
                )
                del self.connection_metadata[session_id]
            
            # Clean up rate limiting history
            if session_id in self.message_history:
                del self.message_history[session_id]
                
        except Exception as e:
            logger.error(f"Error during WebSocket disconnection cleanup: {e}", exc_info=True)
    
    async def handle_message(self, websocket: WebSocket, session_id: str, message_data: dict) -> None:
        """
        Handle incoming WebSocket message and process through LangGraph.
        
        Args:
            websocket: WebSocket connection
            session_id: Session ID of the sender
            message_data: Parsed message data
        """
        try:
            # Get connection metadata
            if session_id not in self.connection_metadata:
                await websocket.close(code=1008, reason="Session not found")
                return
            
            metadata = self.connection_metadata[session_id]
            auth_context = metadata["auth_context"]
            
            # Rate limiting check using new rate limiter service
            client_ip = self._get_client_ip(websocket)
            try:
                await check_websocket_rate_limit(
                    user_id=auth_context.user_id,
                    ip_address=client_ip
                )
            except RateLimitError as e:
                await self._send_error_response(websocket, e)
                return
            
            # Validate message format
            if not self._validate_message(message_data):
                error = ValidationError(
                    "Invalid WebSocket message format",
                    error_code="WS_INVALID_MESSAGE_FORMAT",
                    user_message="Invalid message format. Please refresh and try again.",
                    details={"received_data": message_data}
                )
                await self._send_error_response(websocket, error)
                return
            
            message_type = message_data.get("type")
            
            # Record message received
            metrics_service.record_ws_message_received(message_type)
            
            if message_type == "chat_message":
                await self._handle_chat_message(websocket, auth_context, message_data)
            elif message_type == "clarification_response":
                await self._handle_clarification_response(websocket, auth_context, message_data)
            else:
                error = ValidationError(
                    f"Unknown WebSocket message type: {message_type}",
                    error_code="WS_UNKNOWN_MESSAGE_TYPE",
                    user_message="Invalid message type. Please refresh and try again.",
                    details={"message_type": message_type}
                )
                await self._send_error_response(websocket, error)
                
        except (RateLimitError, ValidationError, ExternalServiceError) as e:
            await self._send_error_response(websocket, e)
        except Exception as e:
            self.log_websocket_error(
                e,
                "Unexpected error handling WebSocket message",
                {"session_id": session_id, "message_type": message_data.get("type")}
            )
            
            error = ExternalServiceError(
                f"Unexpected error handling WebSocket message: {e}",
                error_code="WS_INTERNAL_ERROR",
                user_message="An unexpected error occurred. Please try again.",
                cause=e
            )
            await self._send_error_response(websocket, error)
    
    async def _handle_chat_message(self, websocket: WebSocket, auth_context: AuthContext, message_data: dict) -> None:
        """
        Handle chat message and stream LangGraph execution.
        
        Args:
            websocket: WebSocket connection
            auth_context: Authentication context
            message_data: Chat message data
        """
        try:
            query = message_data.get("query", "").strip()
            conversation_id = message_data.get("conversation_id") or f"conv_{auth_context.user_id}_{int(datetime.utcnow().timestamp())}"
            
            if not query:
                await self._send_error(websocket, "Empty query not allowed", "EMPTY_QUERY")
                return
            
            logger.info(f"Processing chat message for user {auth_context.user_id}: '{query}'")
            
            # Stream LangGraph execution steps
            async for step in self.orchestrator.process_query(
                query=query,
                conversation_id=conversation_id,
                auth_context=auth_context
            ):
                # If client disconnected, stop processing further steps
                if websocket.client_state != WebSocketState.CONNECTED:
                    break
                # Convert GraphStep to WebSocket message
                response_data = {
                    "type": "chat_response",
                    "step_type": step.step_type,
                    "message": step.message,
                    "conversation_id": step.conversation_id,
                    "is_final": step.is_final,
                    "timestamp": datetime.utcnow().isoformat(),
                    "metadata": step.metadata
                }
                
                # Add products if present with final relevance filtering
                if step.products:
                    # Apply final relevance filter based on query
                    filtered_products = self._filter_products_by_query_relevance(
                        step.products, 
                        message_data.get("query", "")
                    )
                    
                    response_data["products"] = [
                        {
                            "id": product.id,
                            "name": product.name,
                            "description": product.description,
                            "image_url": product.image_url if product.image_url and product.image_url.strip() else None,
                            "size": product.size,
                            "color": product.color,
                            "style": product.style,
                            "relevance_score": getattr(product, 'relevance_score', None)
                        }
                        for product in filtered_products
                    ]
                
                await self._send_message(websocket, response_data)
                
                # Record message sent
                metrics_service.record_ws_message_sent(step.step_type)
                
                # If this is a clarification step, we stop here and wait for user response
                if step.step_type == "clarifying" and not step.is_final:
                    break
            
        except Exception as e:
            logger.error(f"Error processing chat message: {e}", exc_info=True)
            await self._send_error(websocket, "Failed to process message", "PROCESSING_ERROR")
    
    async def _handle_clarification_response(self, websocket: WebSocket, auth_context: AuthContext, message_data: dict) -> None:
        """
        Handle clarification response and continue LangGraph execution.
        
        Args:
            websocket: WebSocket connection
            auth_context: Authentication context
            message_data: Clarification response data
        """
        try:
            original_query = message_data.get("original_query", "").strip()
            clarification = message_data.get("clarification", "").strip()
            conversation_id = message_data.get("conversation_id")
            
            if not original_query or not clarification or not conversation_id:
                await self._send_error(websocket, "Missing required fields for clarification", "MISSING_CLARIFICATION_DATA")
                return
            
            logger.info(f"Processing clarification response for user {auth_context.user_id}: '{clarification}'")
            
            # Continue LangGraph execution with clarification
            async for step in self.orchestrator.process_query(
                query=original_query,
                conversation_id=conversation_id,
                auth_context=auth_context,
                user_clarification=clarification
            ):
                # If client disconnected, stop processing further steps
                if websocket.client_state != WebSocketState.CONNECTED:
                    break
                # Convert GraphStep to WebSocket message
                response_data = {
                    "type": "chat_response",
                    "step_type": step.step_type,
                    "message": step.message,
                    "conversation_id": step.conversation_id,
                    "is_final": step.is_final,
                    "timestamp": datetime.utcnow().isoformat(),
                    "metadata": step.metadata
                }
                
                # Add products if present with final relevance filtering
                if step.products:
                    # Apply final relevance filter based on original query
                    filtered_products = self._filter_products_by_query_relevance(
                        step.products, 
                        message_data.get("original_query", "")
                    )
                    
                    response_data["products"] = [
                        {
                            "id": product.id,
                            "name": product.name,
                            "description": product.description,
                            "image_url": product.image_url if product.image_url and product.image_url.strip() else None,
                            "size": product.size,
                            "color": product.color,
                            "style": product.style,
                            "relevance_score": getattr(product, 'relevance_score', None)
                        }
                        for product in filtered_products
                    ]
                
                await self._send_message(websocket, response_data)
                
                # Record message sent
                metrics_service.record_ws_message_sent(step.step_type)
            
        except Exception as e:
            logger.error(f"Error processing clarification response: {e}", exc_info=True)
            await self._send_error(websocket, "Failed to process clarification", "CLARIFICATION_ERROR")
    
    def _check_rate_limit(self, session_id: str) -> bool:
        """
        Check if user is within rate limits.
        
        Args:
            session_id: Session ID to check
            
        Returns:
            True if within limits, False otherwise
        """
        now = datetime.utcnow()
        
        # Get message history for this session
        if session_id not in self.message_history:
            self.message_history[session_id] = []
        
        message_times = self.message_history[session_id]
        
        # Remove messages older than 1 minute
        cutoff_time = now.timestamp() - 60
        message_times[:] = [t for t in message_times if t > cutoff_time]
        
        # Check if under limit
        if len(message_times) >= self.max_messages_per_minute:
            return False
        
        # Add current message time
        message_times.append(now.timestamp())
        return True
    
    def _validate_message(self, message_data: dict) -> bool:
        """
        Validate incoming message format.
        
        Args:
            message_data: Message data to validate
            
        Returns:
            True if valid, False otherwise
        """
        if not isinstance(message_data, dict):
            return False
        
        message_type = message_data.get("type")
        if not message_type:
            return False
        
        # Check for known message types and their required fields
        if message_type == "chat_message":
            return "query" in message_data
        elif message_type == "clarification_response":
            return all(key in message_data for key in ["original_query", "clarification", "conversation_id"])
        
        # For unknown message types, we still consider the format valid
        # (it has a type field), but we'll handle it as unknown type
        return True
    
    def _get_client_ip(self, websocket: WebSocket) -> str:
        """
        Get client IP address from WebSocket.
        
        Args:
            websocket: WebSocket connection
            
        Returns:
            Client IP address
        """
        # Check for forwarded headers
        forwarded_for = websocket.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = websocket.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        # Fallback to client info
        if hasattr(websocket, "client") and websocket.client:
            return websocket.client.host
        
        return "unknown"
    
    def _filter_products_by_query_relevance(self, products: List, query: str) -> List:
        """
        Apply final relevance filtering to products based on query.
        
        Args:
            products: List of products to filter
            query: Original user query
            
        Returns:
            Filtered list of products (maintaining original order)
        """
        if not query or not products:
            return products
        
        # If products are already filtered by enhanced RAG service, still apply light filtering
        # but preserve the order of matching products
        if len(products) <= 15 and all(hasattr(p, 'relevance_score') for p in products):
            logger.info(f"Products appear pre-filtered, applying light category filter while preserving order")
            # Continue with filtering but maintain order
        
        query_lower = query.lower()
        
        # Category-specific filtering (expanded keywords for better matching)
        category_filters = {
            'shoes': ['shoe', 'boot', 'sneaker', 'sandal', 'slipper', 'pump', 'heel', 'loafer', 'oxford', 'moccasin',
                     'footwear', 'running', 'walking', 'athletic', 'casual', 'formal', 'dress', 'work', 'hiking',
                     'comfort', 'slip-on', 'lace-up', 'ankle', 'knee', 'toe', 'sole', 'insole'],
            'clothing': ['dress', 'shirt', 'top', 'blouse', 'sweater', 'jacket', 'coat', 'pant', 'jean', 'skirt',
                        'apparel', 'clothing', 'wear', 'garment', 'outfit', 'fabric', 'cotton', 'polyester'],
            'accessories': ['bag', 'purse', 'wallet', 'belt', 'watch', 'jewelry', 'necklace', 'bracelet',
                           'accessory', 'handbag', 'backpack', 'tote', 'clutch']
        }
        
        # Detect query category
        detected_category = None
        for category, keywords in category_filters.items():
            if any(keyword in query_lower for keyword in keywords):
                detected_category = category
                break
        
        # If no specific category detected, return all products in original order
        if not detected_category:
            return products
        
        # Filter products by detected category while preserving order
        filtered_products = []
        category_keywords = category_filters[detected_category]
        
        for product in products:
            product_text = f"{product.name} {product.description}".lower()
            
            # Check if product matches the detected category
            if any(keyword in product_text for keyword in category_keywords):
                filtered_products.append(product)
            else:
                logger.debug(f"Final filter: excluding '{product.name}' - doesn't match category '{detected_category}'")
        
        logger.info(f"Final relevance filter: {len(products)} -> {len(filtered_products)} products for category '{detected_category}'")
        return filtered_products
    
    async def _send_message(self, websocket: WebSocket, data: dict) -> None:
        """
        Send message to WebSocket client.
        
        Args:
            websocket: WebSocket connection
            data: Data to send
        """
        try:
            # Only require client to be connected; attempt send and handle exceptions
            if getattr(websocket, "client_state", None) != WebSocketState.CONNECTED:
                logger.debug("Skip send: client not connected")
                return
            payload = json.dumps(data)
            logger.debug(f"Sending WS message type={data.get('type')} len={len(payload)}")
            await websocket.send_text(payload)
        except (WebSocketDisconnect, ClientDisconnected, ConnectionClosed, ConnectionClosedOK):
            # Client went away; ignore silently
            logger.debug("Send failed: client disconnected during send")
            return
        except RuntimeError as e:
            # Starlette raises RuntimeError if a close frame has been sent already
            msg = str(e)
            if (
                "close message has been sent" in msg
                or "WebSocket is not connected" in msg
            ):
                logger.debug("Send skipped due to closed socket state")
                return
            logger.error(f"Error sending WebSocket message: {e}", exc_info=True)
        except Exception as e:
            # Log unexpected send errors only
            logger.error(f"Error sending WebSocket message: {e}", exc_info=True)
    
    async def _send_error(self, websocket: WebSocket, message: str, error_code: str) -> None:
        """
        Send error message to WebSocket client (legacy method).
        
        Args:
            websocket: WebSocket connection
            message: Error message
            error_code: Error code
        """
        error_data = {
            "type": "error",
            "error_code": error_code,
            "message": message,
            "timestamp": datetime.utcnow().isoformat()
        }
        await self._send_message(websocket, error_data)
    
    async def _send_error_response(self, websocket: WebSocket, error: Exception) -> None:
        """
        Send structured error response to WebSocket client.
        
        Args:
            websocket: WebSocket connection
            error: ServiceError or other exception
        """
        from utils.errors import ServiceError
        
        if isinstance(error, ServiceError):
            error_response = error.to_response()
            error_data = {
                "type": "error",
                "error_code": error_response.error_code,
                "message": error_response.user_message,
                "category": error_response.category,
                "severity": error_response.severity,
                "retry_after": error_response.retry_after,
                "request_id": error_response.request_id,
                "timestamp": error_response.timestamp
            }
        else:
            # Fallback for non-ServiceError exceptions
            error_data = {
                "type": "error",
                "error_code": "WEBSOCKET_ERROR",
                "message": "An error occurred. Please try again.",
                "category": "internal",
                "severity": "medium",
                "timestamp": datetime.utcnow().isoformat() + 'Z'
            }
        
        await self._send_message(websocket, error_data)
    
    def get_active_connections_count(self) -> int:
        """Get count of active WebSocket connections."""
        return len(self.active_connections)
    
    def get_connections_by_tenant(self, tenant_id: str) -> int:
        """Get count of active connections for a specific tenant."""
        count = 0
        for metadata in self.connection_metadata.values():
            if metadata["auth_context"].tenant_id == tenant_id:
                count += 1
        return count


# Global WebSocket handler instance
websocket_handler = ChatWebSocketHandler()


@router.websocket("/ws/chat")
async def websocket_chat_endpoint(
    websocket: WebSocket,
    session: Optional[str] = Cookie(None, alias="session")
):
    """
    WebSocket endpoint for real-time chat streaming.
    
    Handles connection authentication, message processing, and streaming responses.
    """
    auth_context = None
    
    try:
        # Connect and authenticate
        auth_context = await websocket_handler.connect(websocket, session)
        if not auth_context:
            return  # Connection was closed in connect method
        
        # Message handling loop
        while True:
            try:
                # Receive message
                message_text = await websocket.receive_text()
                
                # Parse JSON
                try:
                    message_data = json.loads(message_text)
                except json.JSONDecodeError:
                    await websocket_handler._send_error(
                        websocket, 
                        "Invalid JSON format", 
                        "INVALID_JSON"
                    )
                    continue
                
                # Handle message
                await websocket_handler.handle_message(
                    websocket, 
                    auth_context.session_id, 
                    message_data
                )
                
            except WebSocketDisconnect:
                logger.info(f"WebSocket client disconnected: {auth_context.session_id}")
                break
            except Exception as e:
                # Don't try to send error messages if WebSocket is already disconnected
                error_str = str(e)
                if not any(phrase in error_str for phrase in [
                    "WebSocket is not connected",
                    "close message has been sent",
                    "ClientDisconnected", 
                    "ConnectionClosedOK",
                    "WebSocketDisconnect"
                ]):
                    logger.error(f"Error in WebSocket message loop: {e}", exc_info=True)
                    try:
                        await websocket_handler._send_error(
                            websocket, 
                            "Internal server error", 
                            "INTERNAL_SERVER_ERROR"
                        )
                    except:
                        pass  # Ignore errors when sending error messages
                else:
                    logger.debug(f"WebSocket already disconnected: {e}")
                break
    
    except Exception as e:
        logger.error(f"Error in WebSocket endpoint: {e}", exc_info=True)
    
    finally:
        # Cleanup on disconnect
        if auth_context:
            await websocket_handler.disconnect(auth_context.session_id)


@router.get("/ws/stats")
async def websocket_stats():
    """
    Get WebSocket connection statistics.
    
    Returns:
        Statistics about active WebSocket connections
    """
    return {
        "active_connections": websocket_handler.get_active_connections_count(),
        "connections_by_tenant": {
            metadata["auth_context"].tenant_id: websocket_handler.get_connections_by_tenant(
                metadata["auth_context"].tenant_id
            )
            for metadata in websocket_handler.connection_metadata.values()
        }
    }