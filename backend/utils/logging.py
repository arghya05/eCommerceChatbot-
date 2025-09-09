"""
Structured logging utilities with request context and error handling.

This module provides enhanced logging capabilities with:
- Request ID tracking
- User and tenant context
- Structured log formatting
- Error categorization
- Performance metrics
"""

import logging
import time
import uuid
import traceback
from typing import Optional, Dict, Any, Union
from contextvars import ContextVar
from datetime import datetime
from functools import wraps

from fastapi import Request
from pydantic import BaseModel

from models.auth import AuthContext


class LogContext(BaseModel):
    """Context information for structured logging."""
    request_id: str
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    session_id: Optional[str] = None
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    endpoint: Optional[str] = None
    method: Optional[str] = None


# Context variables for request-scoped logging
log_context: ContextVar[Optional[LogContext]] = ContextVar('log_context', default=None)


class StructuredFormatter(logging.Formatter):
    """
    Custom formatter that adds structured context to log records.
    
    Includes request_id, user_id, tenant_id, and other contextual information
    in every log message for better traceability.
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record with structured context.
        
        Args:
            record: Log record to format
            
        Returns:
            Formatted log message with context
        """
        # Get current context
        context = log_context.get()
        
        # Add context fields to record
        if context:
            record.request_id = context.request_id
            record.user_id = context.user_id or 'anonymous'
            record.tenant_id = context.tenant_id or 'unknown'
            record.session_id = context.session_id[:8] + '...' if context.session_id else 'none'
            record.client_ip = context.client_ip or 'unknown'
            record.endpoint = context.endpoint or 'unknown'
            record.method = context.method or 'unknown'
        else:
            record.request_id = 'no-context'
            record.user_id = 'anonymous'
            record.tenant_id = 'unknown'
            record.session_id = 'none'
            record.client_ip = 'unknown'
            record.endpoint = 'unknown'
            record.method = 'unknown'
        
        # Add file and line information
        record.location = f"{record.filename}:{record.lineno}"
        
        # Format timestamp
        record.timestamp = datetime.utcnow().isoformat() + 'Z'
        
        return super().format(record)


def setup_structured_logging(log_level: str = "INFO") -> None:
    """
    Set up structured logging for the application.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    # Create structured formatter
    formatter = StructuredFormatter(
        fmt=(
            '%(timestamp)s - %(name)s - %(levelname)s - '
            '[req:%(request_id)s|user:%(user_id)s|tenant:%(tenant_id)s|session:%(session_id)s] - '
            '%(location)s - %(message)s'
        )
    )
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Add console handler with structured formatter
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # Set specific logger levels
    logging.getLogger('uvicorn.access').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)


def set_log_context(
    request_id: str,
    user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    session_id: Optional[str] = None,
    client_ip: Optional[str] = None,
    user_agent: Optional[str] = None,
    endpoint: Optional[str] = None,
    method: Optional[str] = None
) -> None:
    """
    Set logging context for the current request.
    
    Args:
        request_id: Unique request identifier
        user_id: User identifier
        tenant_id: Tenant identifier
        session_id: Session identifier
        client_ip: Client IP address
        user_agent: Client user agent
        endpoint: API endpoint path
        method: HTTP method
    """
    context = LogContext(
        request_id=request_id,
        user_id=user_id,
        tenant_id=tenant_id,
        session_id=session_id,
        client_ip=client_ip,
        user_agent=user_agent,
        endpoint=endpoint,
        method=method
    )
    log_context.set(context)


def set_log_context_from_request(request: Request, auth_context: Optional[AuthContext] = None) -> str:
    """
    Set logging context from FastAPI request and auth context.
    
    Args:
        request: FastAPI request object
        auth_context: Optional authentication context
        
    Returns:
        Generated request ID
    """
    # Generate request ID if not present
    request_id = getattr(request.state, 'request_id', None)
    if not request_id:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
    
    # Extract client information
    client_ip = _get_client_ip(request)
    user_agent = request.headers.get('user-agent')
    
    # Set context
    set_log_context(
        request_id=request_id,
        user_id=auth_context.user_id if auth_context else None,
        tenant_id=auth_context.tenant_id if auth_context else None,
        session_id=auth_context.session_id if auth_context else None,
        client_ip=client_ip,
        user_agent=user_agent,
        endpoint=request.url.path,
        method=request.method
    )
    
    return request_id


def clear_log_context() -> None:
    """Clear the current logging context."""
    log_context.set(None)


def get_current_context() -> Optional[LogContext]:
    """
    Get the current logging context.
    
    Returns:
        Current LogContext or None if not set
    """
    return log_context.get()


def log_performance(operation: str, duration_ms: float, metadata: Optional[Dict[str, Any]] = None) -> None:
    """
    Log performance metrics for operations.
    
    Args:
        operation: Name of the operation
        duration_ms: Duration in milliseconds
        metadata: Additional metadata to log
    """
    logger = logging.getLogger(__name__)
    
    log_data = {
        'operation': operation,
        'duration_ms': round(duration_ms, 2),
        'metadata': metadata or {}
    }
    
    # Log as warning if operation is slow
    if duration_ms > 5000:  # 5 seconds
        logger.warning(f"Slow operation detected: {operation} took {duration_ms:.2f}ms", extra=log_data)
    elif duration_ms > 1000:  # 1 second
        logger.info(f"Operation completed: {operation} took {duration_ms:.2f}ms", extra=log_data)
    else:
        logger.debug(f"Operation completed: {operation} took {duration_ms:.2f}ms", extra=log_data)


def log_error_with_context(
    logger: logging.Logger,
    error: Exception,
    message: str,
    error_code: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> None:
    """
    Log error with full context and stack trace.
    
    Args:
        logger: Logger instance to use
        error: Exception that occurred
        message: Human-readable error message
        error_code: Optional error code for categorization
        metadata: Additional metadata to include
    """
    log_data = {
        'error_type': type(error).__name__,
        'error_message': str(error),
        'error_code': error_code,
        'metadata': metadata or {},
        'stack_trace': traceback.format_exc()
    }
    
    logger.error(f"{message}: {error}", extra=log_data, exc_info=True)


def performance_monitor(operation_name: Optional[str] = None):
    """
    Decorator to monitor function performance and log metrics.
    
    Args:
        operation_name: Optional custom operation name
        
    Returns:
        Decorated function
    """
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            op_name = operation_name or f"{func.__module__}.{func.__name__}"
            start_time = time.time()
            
            try:
                result = await func(*args, **kwargs)
                duration_ms = (time.time() - start_time) * 1000
                log_performance(op_name, duration_ms, {'success': True})
                return result
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                log_performance(op_name, duration_ms, {'success': False, 'error': str(e)})
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            op_name = operation_name or f"{func.__module__}.{func.__name__}"
            start_time = time.time()
            
            try:
                result = func(*args, **kwargs)
                duration_ms = (time.time() - start_time) * 1000
                log_performance(op_name, duration_ms, {'success': True})
                return result
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                log_performance(op_name, duration_ms, {'success': False, 'error': str(e)})
                raise
        
        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator


def _get_client_ip(request: Request) -> str:
    """
    Extract client IP address from request.
    
    Args:
        request: FastAPI request object
        
    Returns:
        Client IP address
    """
    # Check for forwarded headers (when behind proxy)
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    # Fallback to direct connection
    if hasattr(request, "client") and request.client:
        return request.client.host
    
    return "unknown"


# Logger for this module
logger = logging.getLogger(__name__)