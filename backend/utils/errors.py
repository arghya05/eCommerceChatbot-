"""
Comprehensive error handling utilities with user-friendly messages and recovery mechanisms.

This module provides:
- Standardized error response formats
- Error categorization and mapping
- User-friendly error messages
- Error recovery mechanisms
- Circuit breaker patterns for external services
"""

import logging
import time
from typing import Dict, Any, Optional, Union, Callable, Awaitable
from enum import Enum
from datetime import datetime, timedelta
from functools import wraps

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from utils.logging import log_error_with_context, get_current_context


class ErrorCategory(str, Enum):
    """Categories of errors for better handling and user messaging."""
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    VALIDATION = "validation"
    NOT_FOUND = "not_found"
    RATE_LIMIT = "rate_limit"
    EXTERNAL_SERVICE = "external_service"
    DATABASE = "database"
    NETWORK = "network"
    INTERNAL = "internal"
    BUSINESS_LOGIC = "business_logic"


class ErrorSeverity(str, Enum):
    """Error severity levels for logging and alerting."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorResponse(BaseModel):
    """Standardized error response format."""
    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    retry_after: Optional[int] = None
    request_id: Optional[str] = None
    timestamp: str
    category: ErrorCategory
    severity: ErrorSeverity
    user_message: str  # User-friendly message
    technical_message: Optional[str] = None  # Technical details for debugging


class ServiceError(Exception):
    """Base exception for service-level errors with enhanced context."""
    
    def __init__(
        self,
        message: str,
        error_code: str,
        category: ErrorCategory,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        user_message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        retry_after: Optional[int] = None,
        cause: Optional[Exception] = None
    ):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.category = category
        self.severity = severity
        self.user_message = user_message or self._get_default_user_message()
        self.details = details or {}
        self.retry_after = retry_after
        self.cause = cause
    
    def _get_default_user_message(self) -> str:
        """Get default user-friendly message based on category."""
        default_messages = {
            ErrorCategory.AUTHENTICATION: "Please log in to continue.",
            ErrorCategory.AUTHORIZATION: "You don't have permission to perform this action.",
            ErrorCategory.VALIDATION: "Please check your input and try again.",
            ErrorCategory.NOT_FOUND: "The requested resource was not found.",
            ErrorCategory.RATE_LIMIT: "Too many requests. Please try again later.",
            ErrorCategory.EXTERNAL_SERVICE: "A service is temporarily unavailable. Please try again later.",
            ErrorCategory.DATABASE: "A temporary issue occurred. Please try again.",
            ErrorCategory.NETWORK: "Network connection issue. Please check your connection and try again.",
            ErrorCategory.INTERNAL: "An unexpected error occurred. Please try again later.",
            ErrorCategory.BUSINESS_LOGIC: "Unable to complete the request due to business rules."
        }
        return default_messages.get(self.category, "An error occurred. Please try again.")
    
    def to_response(self) -> ErrorResponse:
        """Convert to standardized error response."""
        context = get_current_context()
        
        return ErrorResponse(
            error_code=self.error_code,
            message=self.message,
            details=self.details,
            retry_after=self.retry_after,
            request_id=context.request_id if context else None,
            timestamp=datetime.utcnow().isoformat() + 'Z',
            category=self.category,
            severity=self.severity,
            user_message=self.user_message,
            technical_message=self.message if self.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL] else None
        )


# Specific error types
class AuthenticationError(ServiceError):
    """Authentication-related errors."""
    
    def __init__(self, message: str, error_code: str = "AUTH_FAILED", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.AUTHENTICATION,
            severity=ErrorSeverity.MEDIUM,
            **kwargs
        )


class AuthorizationError(ServiceError):
    """Authorization-related errors."""
    
    def __init__(self, message: str, error_code: str = "AUTH_FORBIDDEN", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.AUTHORIZATION,
            severity=ErrorSeverity.MEDIUM,
            **kwargs
        )


class ValidationError(ServiceError):
    """Input validation errors."""
    
    def __init__(self, message: str, error_code: str = "VALIDATION_FAILED", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.LOW,
            **kwargs
        )


class NotFoundError(ServiceError):
    """Resource not found errors."""
    
    def __init__(self, message: str, error_code: str = "NOT_FOUND", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.NOT_FOUND,
            severity=ErrorSeverity.LOW,
            **kwargs
        )


class RateLimitError(ServiceError):
    """Rate limiting errors."""
    
    def __init__(self, message: str, error_code: str = "RATE_LIMIT_EXCEEDED", retry_after: int = 60, **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.RATE_LIMIT,
            severity=ErrorSeverity.MEDIUM,
            retry_after=retry_after,
            **kwargs
        )


class ExternalServiceError(ServiceError):
    """External service errors."""
    
    def __init__(self, message: str, error_code: str = "EXTERNAL_SERVICE_ERROR", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.EXTERNAL_SERVICE,
            severity=ErrorSeverity.HIGH,
            **kwargs
        )


class DatabaseError(ServiceError):
    """Database-related errors."""
    
    def __init__(self, message: str, error_code: str = "DATABASE_ERROR", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.DATABASE,
            severity=ErrorSeverity.HIGH,
            **kwargs
        )


class NetworkError(ServiceError):
    """Network-related errors."""
    
    def __init__(self, message: str, error_code: str = "NETWORK_ERROR", **kwargs):
        super().__init__(
            message=message,
            error_code=error_code,
            category=ErrorCategory.NETWORK,
            severity=ErrorSeverity.MEDIUM,
            **kwargs
        )


class CircuitBreakerState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, rejecting requests
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreaker:
    """
    Circuit breaker pattern implementation for external service calls.
    
    Prevents cascading failures by temporarily stopping calls to failing services.
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = Exception
    ):
        """
        Initialize circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before trying again
            expected_exception: Exception type that triggers circuit breaker
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitBreakerState.CLOSED
        
        self.logger = logging.getLogger(f"{__name__}.CircuitBreaker")
    
    def __call__(self, func: Callable) -> Callable:
        """Decorator to wrap function with circuit breaker."""
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await self._call_async(func, *args, **kwargs)
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return self._call_sync(func, *args, **kwargs)
        
        # Return appropriate wrapper
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    async def _call_async(self, func: Callable, *args, **kwargs):
        """Execute async function with circuit breaker protection."""
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                self.logger.info("Circuit breaker moving to HALF_OPEN state")
            else:
                raise ExternalServiceError(
                    f"Circuit breaker is OPEN for {func.__name__}",
                    error_code="CIRCUIT_BREAKER_OPEN",
                    retry_after=self.recovery_timeout
                )
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise ExternalServiceError(
                f"Service call failed: {str(e)}",
                error_code="SERVICE_CALL_FAILED",
                cause=e
            )
    
    def _call_sync(self, func: Callable, *args, **kwargs):
        """Execute sync function with circuit breaker protection."""
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                self.logger.info("Circuit breaker moving to HALF_OPEN state")
            else:
                raise ExternalServiceError(
                    f"Circuit breaker is OPEN for {func.__name__}",
                    error_code="CIRCUIT_BREAKER_OPEN",
                    retry_after=self.recovery_timeout
                )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise ExternalServiceError(
                f"Service call failed: {str(e)}",
                error_code="SERVICE_CALL_FAILED",
                cause=e
            )
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self.last_failure_time is None:
            return True
        
        return datetime.utcnow() - self.last_failure_time >= timedelta(seconds=self.recovery_timeout)
    
    def _on_success(self) -> None:
        """Handle successful call."""
        if self.state == CircuitBreakerState.HALF_OPEN:
            self.logger.info("Circuit breaker moving to CLOSED state after successful call")
        
        self.failure_count = 0
        self.state = CircuitBreakerState.CLOSED
    
    def _on_failure(self) -> None:
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitBreakerState.OPEN
            self.logger.warning(
                f"Circuit breaker OPENED after {self.failure_count} failures. "
                f"Will retry after {self.recovery_timeout} seconds."
            )


def create_error_handler(logger: logging.Logger):
    """
    Create a comprehensive error handler for FastAPI applications.
    
    Args:
        logger: Logger instance to use for error logging
        
    Returns:
        Error handler function
    """
    async def error_handler(request: Request, exc: Exception) -> JSONResponse:
        """
        Handle exceptions and return standardized error responses.
        
        Args:
            request: FastAPI request object
            exc: Exception that occurred
            
        Returns:
            JSONResponse with error details
        """
        # Handle ServiceError instances
        if isinstance(exc, ServiceError):
            log_error_with_context(
                logger,
                exc,
                f"Service error in {request.method} {request.url.path}",
                exc.error_code,
                exc.details
            )
            
            response = exc.to_response()
            status_code = _get_status_code_for_category(exc.category)
            
            return JSONResponse(
                status_code=status_code,
                content=response.model_dump()
            )
        
        # Handle HTTPException
        elif isinstance(exc, HTTPException):
            # Handle both string and dict detail formats
            if isinstance(exc.detail, dict):
                # Extract fields from dictionary detail
                error_code = exc.detail.get("error_code", f"HTTP_{exc.status_code}")
                message = exc.detail.get("message", str(exc.detail))
                user_message = exc.detail.get("user_message", _get_user_message_for_status_code(exc.status_code))
                category_str = exc.detail.get("category", _get_category_for_status_code(exc.status_code).value)
                details = exc.detail.get("details")
                
                # Convert category string to enum if needed
                try:
                    category = ErrorCategory(category_str) if isinstance(category_str, str) else category_str
                except ValueError:
                    category = _get_category_for_status_code(exc.status_code)
                
                error_response = ErrorResponse(
                    error_code=error_code,
                    message=message,
                    request_id=getattr(request.state, 'request_id', None),
                    timestamp=datetime.utcnow().isoformat() + 'Z',
                    category=category,
                    severity=ErrorSeverity.MEDIUM,
                    user_message=user_message,
                    details=details
                )
            else:
                # Handle string detail format
                error_response = ErrorResponse(
                    error_code=f"HTTP_{exc.status_code}",
                    message=str(exc.detail),
                    request_id=getattr(request.state, 'request_id', None),
                    timestamp=datetime.utcnow().isoformat() + 'Z',
                    category=_get_category_for_status_code(exc.status_code),
                    severity=ErrorSeverity.MEDIUM,
                    user_message=_get_user_message_for_status_code(exc.status_code)
                )
            
            log_error_with_context(
                logger,
                exc,
                f"HTTP error in {request.method} {request.url.path}",
                error_response.error_code
            )
            
            return JSONResponse(
                status_code=exc.status_code,
                content=error_response.model_dump()
            )
        
        # Handle unexpected exceptions
        else:
            error_response = ErrorResponse(
                error_code="INTERNAL_SERVER_ERROR",
                message="An unexpected error occurred",
                request_id=getattr(request.state, 'request_id', None),
                timestamp=datetime.utcnow().isoformat() + 'Z',
                category=ErrorCategory.INTERNAL,
                severity=ErrorSeverity.CRITICAL,
                user_message="Something went wrong. Please try again later.",
                technical_message=str(exc)
            )
            
            log_error_with_context(
                logger,
                exc,
                f"Unexpected error in {request.method} {request.url.path}",
                error_response.error_code
            )
            
            return JSONResponse(
                status_code=500,
                content=error_response.model_dump()
            )
    
    return error_handler


def _get_status_code_for_category(category: ErrorCategory) -> int:
    """Map error category to HTTP status code."""
    mapping = {
        ErrorCategory.AUTHENTICATION: 401,
        ErrorCategory.AUTHORIZATION: 403,
        ErrorCategory.VALIDATION: 400,
        ErrorCategory.NOT_FOUND: 404,
        ErrorCategory.RATE_LIMIT: 429,
        ErrorCategory.EXTERNAL_SERVICE: 503,
        ErrorCategory.DATABASE: 503,
        ErrorCategory.NETWORK: 503,
        ErrorCategory.INTERNAL: 500,
        ErrorCategory.BUSINESS_LOGIC: 422
    }
    return mapping.get(category, 500)


def _get_category_for_status_code(status_code: int) -> ErrorCategory:
    """Map HTTP status code to error category."""
    mapping = {
        400: ErrorCategory.VALIDATION,
        401: ErrorCategory.AUTHENTICATION,
        403: ErrorCategory.AUTHORIZATION,
        404: ErrorCategory.NOT_FOUND,
        422: ErrorCategory.BUSINESS_LOGIC,
        429: ErrorCategory.RATE_LIMIT,
        500: ErrorCategory.INTERNAL,
        502: ErrorCategory.EXTERNAL_SERVICE,
        503: ErrorCategory.EXTERNAL_SERVICE,
        504: ErrorCategory.NETWORK
    }
    return mapping.get(status_code, ErrorCategory.INTERNAL)


def _get_user_message_for_status_code(status_code: int) -> str:
    """Get user-friendly message for HTTP status code."""
    messages = {
        400: "Please check your request and try again.",
        401: "Please log in to continue.",
        403: "You don't have permission to perform this action.",
        404: "The requested resource was not found.",
        422: "Unable to process your request due to validation errors.",
        429: "Too many requests. Please try again later.",
        500: "An unexpected error occurred. Please try again later.",
        502: "A service is temporarily unavailable. Please try again later.",
        503: "The service is temporarily unavailable. Please try again later.",
        504: "The request timed out. Please try again."
    }
    return messages.get(status_code, "An error occurred. Please try again.")


# Pre-configured circuit breakers for common services
openrouter_circuit_breaker = CircuitBreaker(
    failure_threshold=3,
    recovery_timeout=30,
    expected_exception=Exception
)

azure_openai_circuit_breaker = CircuitBreaker(
    failure_threshold=3,
    recovery_timeout=30,
    expected_exception=Exception
)

database_circuit_breaker = CircuitBreaker(
    failure_threshold=5,
    recovery_timeout=10,
    expected_exception=Exception
)


# Logger for this module
logger = logging.getLogger(__name__)