"""
Logging middleware for request context tracking and structured logging.

This middleware:
- Generates unique request IDs
- Sets up logging context for each request
- Tracks request/response metrics
- Handles error logging with context
"""

import time
import uuid
import logging
from typing import Callable, Awaitable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from utils.logging import (
    set_log_context_from_request,
    clear_log_context,
    log_performance,
    get_current_context
)
from middleware.auth_middleware import get_auth_context
from services.metrics_service import metrics_service


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for request context tracking and performance logging.
    
    This middleware runs before authentication middleware to ensure
    all requests have proper logging context.
    """
    
    def __init__(self, app: ASGIApp):
        """
        Initialize logging middleware.
        
        Args:
            app: ASGI application
        """
        super().__init__(app)
        self.logger = logging.getLogger(__name__)
    
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """
        Process request with logging context and performance tracking.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware/handler in chain
            
        Returns:
            HTTP response with performance headers
        """
        start_time = time.time()
        
        # Generate request ID
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Set initial logging context (without auth info)
        set_log_context_from_request(request)
        
        # Log request start
        self.logger.info(
            f"Request started: {request.method} {request.url.path}",
            extra={
                'request_method': request.method,
                'request_path': request.url.path,
                'request_query': str(request.query_params),
                'content_length': request.headers.get('content-length'),
                'user_agent': request.headers.get('user-agent')
            }
        )
        
        try:
            # Process request
            response = await call_next(request)
            
            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000
            duration_seconds = duration_ms / 1000
            
            # Update logging context with auth info if available
            auth_context = get_auth_context(request)
            if auth_context:
                set_log_context_from_request(request, auth_context)
            
            # Record HTTP request metrics
            metrics_service.record_http_request(
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_seconds=duration_seconds
            )
            
            # Log request completion
            self.logger.info(
                f"Request completed: {request.method} {request.url.path} - "
                f"Status: {response.status_code}, Duration: {duration_ms:.2f}ms",
                extra={
                    'request_method': request.method,
                    'request_path': request.url.path,
                    'response_status': response.status_code,
                    'duration_ms': round(duration_ms, 2),
                    'response_size': response.headers.get('content-length')
                }
            )
            
            # Log performance metrics
            log_performance(
                f"{request.method} {request.url.path}",
                duration_ms,
                {
                    'status_code': response.status_code,
                    'user_id': auth_context.user_id if auth_context else None,
                    'tenant_id': auth_context.tenant_id if auth_context else None
                }
            )
            
            # Add performance headers
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
            
            return response
            
        except Exception as e:
            # Calculate duration for failed requests
            duration_ms = (time.time() - start_time) * 1000
            duration_seconds = duration_ms / 1000
            
            # Record HTTP request metrics for failed requests (status 500)
            metrics_service.record_http_request(
                method=request.method,
                path=request.url.path,
                status_code=500,
                duration_seconds=duration_seconds
            )
            
            # Log error with context
            self.logger.error(
                f"Request failed: {request.method} {request.url.path} - "
                f"Error: {type(e).__name__}: {str(e)}, Duration: {duration_ms:.2f}ms",
                extra={
                    'request_method': request.method,
                    'request_path': request.url.path,
                    'error_type': type(e).__name__,
                    'error_message': str(e),
                    'duration_ms': round(duration_ms, 2)
                },
                exc_info=True
            )
            
            # Log performance metrics for failed requests
            log_performance(
                f"{request.method} {request.url.path}",
                duration_ms,
                {
                    'success': False,
                    'error_type': type(e).__name__,
                    'error_message': str(e)
                }
            )
            
            # Re-raise the exception to be handled by error handlers
            raise
            
        finally:
            # Clear logging context
            clear_log_context()


class WebSocketLoggingMixin:
    """
    Mixin class for WebSocket handlers to add structured logging.
    
    Provides methods for setting up logging context in WebSocket connections.
    """
    
    def __init__(self):
        """Initialize WebSocket logging mixin."""
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def set_websocket_context(
        self,
        connection_id: str,
        user_id: str,
        tenant_id: str,
        session_id: str,
        client_ip: str
    ) -> None:
        """
        Set logging context for WebSocket connection.
        
        Args:
            connection_id: Unique connection identifier
            user_id: User identifier
            tenant_id: Tenant identifier
            session_id: Session identifier
            client_ip: Client IP address
        """
        from utils.logging import set_log_context
        
        set_log_context(
            request_id=connection_id,
            user_id=user_id,
            tenant_id=tenant_id,
            session_id=session_id,
            client_ip=client_ip,
            endpoint="/ws/chat",
            method="WEBSOCKET"
        )
    
    def log_websocket_event(
        self,
        event: str,
        message: str,
        metadata: dict = None
    ) -> None:
        """
        Log WebSocket event with context.
        
        Args:
            event: Event type (connect, disconnect, message, error)
            message: Log message
            metadata: Additional metadata
        """
        self.logger.info(
            f"WebSocket {event}: {message}",
            extra={
                'websocket_event': event,
                'metadata': metadata or {}
            }
        )
    
    def log_websocket_error(
        self,
        error: Exception,
        message: str,
        metadata: dict = None
    ) -> None:
        """
        Log WebSocket error with context.
        
        Args:
            error: Exception that occurred
            message: Error message
            metadata: Additional metadata
        """
        from utils.logging import log_error_with_context
        
        log_error_with_context(
            self.logger,
            error,
            f"WebSocket error: {message}",
            error_code="WEBSOCKET_ERROR",
            metadata=metadata
        )
    
    def clear_websocket_context(self) -> None:
        """Clear WebSocket logging context."""
        clear_log_context()


# Logger for this module
logger = logging.getLogger(__name__)