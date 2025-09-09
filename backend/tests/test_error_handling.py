"""
Tests for comprehensive error handling and logging functionality.

Tests cover:
- Structured logging with context
- Error response formatting
- Circuit breaker functionality
- Error recovery mechanisms
- User-friendly error messages
"""

import pytest
import logging
import json
import time
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime
from typing import Dict, Any

from fastapi import Request, HTTPException
from fastapi.testclient import TestClient
from fastapi.responses import JSONResponse

from utils.logging import (
    LogContext,
    StructuredFormatter,
    set_log_context,
    clear_log_context,
    get_current_context,
    log_performance,
    log_error_with_context,
    performance_monitor
)
from utils.errors import (
    ErrorCategory,
    ErrorSeverity,
    ErrorResponse,
    ServiceError,
    AuthenticationError,
    AuthorizationError,
    ValidationError,
    NotFoundError,
    RateLimitError,
    ExternalServiceError,
    DatabaseError,
    NetworkError,
    CircuitBreaker,
    CircuitBreakerState,
    create_error_handler
)
from models.auth import AuthContext


class TestStructuredLogging:
    """Test structured logging functionality."""
    
    def test_log_context_creation(self):
        """Test LogContext creation and validation."""
        context = LogContext(
            request_id="test-123",
            user_id="user-456",
            tenant_id="tenant-789",
            session_id="session-abc",
            client_ip="192.168.1.1",
            endpoint="/api/test",
            method="POST"
        )
        
        assert context.request_id == "test-123"
        assert context.user_id == "user-456"
        assert context.tenant_id == "tenant-789"
        assert context.session_id == "session-abc"
        assert context.client_ip == "192.168.1.1"
        assert context.endpoint == "/api/test"
        assert context.method == "POST"
    
    def test_set_and_get_log_context(self):
        """Test setting and getting log context."""
        # Clear any existing context
        clear_log_context()
        assert get_current_context() is None
        
        # Set context
        set_log_context(
            request_id="test-123",
            user_id="user-456",
            tenant_id="tenant-789"
        )
        
        context = get_current_context()
        assert context is not None
        assert context.request_id == "test-123"
        assert context.user_id == "user-456"
        assert context.tenant_id == "tenant-789"
        
        # Clear context
        clear_log_context()
        assert get_current_context() is None
    
    def test_structured_formatter(self, caplog):
        """Test structured log formatter."""
        # Set up context
        set_log_context(
            request_id="test-123",
            user_id="user-456",
            tenant_id="tenant-789",
            session_id="session-abc",
            client_ip="192.168.1.1",
            endpoint="/api/test",
            method="POST"
        )
        
        # Create logger with structured formatter
        logger = logging.getLogger("test_structured_logger")
        logger.setLevel(logging.INFO)
        
        # Remove any existing handlers to avoid interference
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
        
        formatter = StructuredFormatter(
            fmt='%(request_id)s - %(user_id)s - %(tenant_id)s - %(message)s'
        )
        
        # Create a handler and set formatter
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False  # Prevent propagation to root logger
        
        # Test the formatter directly
        record = logging.LogRecord(
            name="test_structured_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test message",
            args=(),
            exc_info=None
        )
        
        formatted_message = formatter.format(record)
        
        # Check that context was included in formatted message
        assert "test-123" in formatted_message
        assert "user-456" in formatted_message
        assert "tenant-789" in formatted_message
        assert "Test message" in formatted_message
        
        # Clean up
        logger.removeHandler(handler)
        clear_log_context()
    
    def test_log_performance(self, caplog):
        """Test performance logging."""
        with caplog.at_level(logging.DEBUG):
            log_performance("test_operation", 500.0, {"key": "value"})
        
        # Should log at DEBUG level for fast operations
        assert "test_operation took 500.00ms" in caplog.text
        
        caplog.clear()
        
        with caplog.at_level(logging.INFO):
            log_performance("slow_operation", 2000.0, {"slow": True})
        
        # Should log at INFO level for slower operations
        assert "slow_operation took 2000.00ms" in caplog.text
    
    def test_log_error_with_context(self, caplog):
        """Test error logging with context."""
        set_log_context(request_id="test-123", user_id="user-456")
        
        logger = logging.getLogger("test_error_logger")
        
        try:
            raise ValueError("Test error")
        except ValueError as e:
            with caplog.at_level(logging.ERROR):
                log_error_with_context(
                    logger,
                    e,
                    "Test error occurred",
                    "TEST_ERROR",
                    {"context": "test"}
                )
        
        assert "Test error occurred" in caplog.text
        assert "ValueError" in caplog.text
        
        clear_log_context()
    
    @pytest.mark.asyncio
    async def test_performance_monitor_decorator(self, caplog):
        """Test performance monitoring decorator."""
        
        @performance_monitor("test_async_operation")
        async def async_test_function():
            await asyncio.sleep(0.1)
            return "success"
        
        @performance_monitor("test_sync_operation")
        def sync_test_function():
            time.sleep(0.1)
            return "success"
        
        # Test async function
        with caplog.at_level(logging.DEBUG):
            result = await async_test_function()
            assert result == "success"
        
        assert "test_async_operation" in caplog.text
        
        caplog.clear()
        
        # Test sync function
        with caplog.at_level(logging.DEBUG):
            result = sync_test_function()
            assert result == "success"
        
        assert "test_sync_operation" in caplog.text


class TestErrorHandling:
    """Test error handling functionality."""
    
    def test_service_error_creation(self):
        """Test ServiceError creation and response formatting."""
        error = ServiceError(
            message="Test error",
            error_code="TEST_ERROR",
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.MEDIUM,
            user_message="Please check your input",
            details={"field": "value"},
            retry_after=30
        )
        
        assert error.message == "Test error"
        assert error.error_code == "TEST_ERROR"
        assert error.category == ErrorCategory.VALIDATION
        assert error.severity == ErrorSeverity.MEDIUM
        assert error.user_message == "Please check your input"
        assert error.details == {"field": "value"}
        assert error.retry_after == 30
    
    def test_service_error_to_response(self):
        """Test ServiceError to ErrorResponse conversion."""
        set_log_context(request_id="test-123")
        
        error = ValidationError(
            message="Invalid input",
            error_code="VALIDATION_FAILED",
            user_message="Please check your input",
            details={"field": "email"}
        )
        
        response = error.to_response()
        
        assert response.error_code == "VALIDATION_FAILED"
        assert response.message == "Invalid input"
        assert response.user_message == "Please check your input"
        assert response.category == ErrorCategory.VALIDATION
        assert response.severity == ErrorSeverity.LOW
        assert response.details == {"field": "email"}
        assert response.request_id == "test-123"
        
        clear_log_context()
    
    def test_specific_error_types(self):
        """Test specific error type creation."""
        # Authentication error
        auth_error = AuthenticationError("Invalid credentials")
        assert auth_error.category == ErrorCategory.AUTHENTICATION
        assert auth_error.error_code == "AUTH_FAILED"
        
        # Authorization error
        authz_error = AuthorizationError("Access denied")
        assert authz_error.category == ErrorCategory.AUTHORIZATION
        assert authz_error.error_code == "AUTH_FORBIDDEN"
        
        # Validation error
        validation_error = ValidationError("Invalid input")
        assert validation_error.category == ErrorCategory.VALIDATION
        assert validation_error.error_code == "VALIDATION_FAILED"
        
        # Not found error
        not_found_error = NotFoundError("Resource not found")
        assert not_found_error.category == ErrorCategory.NOT_FOUND
        assert not_found_error.error_code == "NOT_FOUND"
        
        # Rate limit error
        rate_limit_error = RateLimitError("Too many requests", retry_after=60)
        assert rate_limit_error.category == ErrorCategory.RATE_LIMIT
        assert rate_limit_error.error_code == "RATE_LIMIT_EXCEEDED"
        assert rate_limit_error.retry_after == 60
        
        # External service error
        service_error = ExternalServiceError("Service unavailable")
        assert service_error.category == ErrorCategory.EXTERNAL_SERVICE
        assert service_error.error_code == "EXTERNAL_SERVICE_ERROR"
        
        # Database error
        db_error = DatabaseError("Database connection failed")
        assert db_error.category == ErrorCategory.DATABASE
        assert db_error.error_code == "DATABASE_ERROR"
        
        # Network error
        network_error = NetworkError("Connection timeout")
        assert network_error.category == ErrorCategory.NETWORK
        assert network_error.error_code == "NETWORK_ERROR"
    
    def test_default_user_messages(self):
        """Test default user-friendly messages for different error categories."""
        auth_error = AuthenticationError("Invalid token")
        assert "log in" in auth_error.user_message.lower()
        
        authz_error = AuthorizationError("Insufficient permissions")
        assert "permission" in authz_error.user_message.lower()
        
        validation_error = ValidationError("Invalid format")
        assert "check your input" in validation_error.user_message.lower()
        
        not_found_error = NotFoundError("User not found")
        assert "not found" in not_found_error.user_message.lower()
        
        rate_limit_error = RateLimitError("Too many requests")
        assert "try again later" in rate_limit_error.user_message.lower()


class TestCircuitBreaker:
    """Test circuit breaker functionality."""
    
    def test_circuit_breaker_initialization(self):
        """Test circuit breaker initialization."""
        cb = CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=30,
            expected_exception=ValueError
        )
        
        assert cb.failure_threshold == 3
        assert cb.recovery_timeout == 30
        assert cb.expected_exception == ValueError
        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0
    
    def test_circuit_breaker_success(self):
        """Test circuit breaker with successful calls."""
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=10)
        
        @cb
        def successful_function():
            return "success"
        
        # Multiple successful calls should keep circuit closed
        for _ in range(5):
            result = successful_function()
            assert result == "success"
            assert cb.state == CircuitBreakerState.CLOSED
            assert cb.failure_count == 0
    
    def test_circuit_breaker_failure_and_recovery(self):
        """Test circuit breaker failure handling and recovery."""
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=1)
        
        call_count = 0
        
        @cb
        def failing_function():
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise ValueError("Test failure")
            return "success"
        
        # First failure
        with pytest.raises(ExternalServiceError):
            failing_function()
        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 1
        
        # Second failure - should open circuit
        with pytest.raises(ExternalServiceError):
            failing_function()
        assert cb.state == CircuitBreakerState.OPEN
        assert cb.failure_count == 2
        
        # Third call should be rejected immediately
        with pytest.raises(ExternalServiceError) as exc_info:
            failing_function()
        assert "Circuit breaker is OPEN" in str(exc_info.value)
        assert call_count == 2  # Function wasn't actually called
        
        # Wait for recovery timeout
        time.sleep(1.1)
        
        # Next call should succeed and close circuit
        result = failing_function()
        assert result == "success"
        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_async(self):
        """Test circuit breaker with async functions."""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=1)
        
        call_count = 0
        
        @cb
        async def async_failing_function():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("Async test failure")
            return "async success"
        
        # First call should fail and open circuit
        with pytest.raises(ExternalServiceError):
            await async_failing_function()
        assert cb.state == CircuitBreakerState.OPEN
        
        # Second call should be rejected
        with pytest.raises(ExternalServiceError) as exc_info:
            await async_failing_function()
        assert "Circuit breaker is OPEN" in str(exc_info.value)
        assert call_count == 1
        
        # Wait and try again
        time.sleep(1.1)
        result = await async_failing_function()
        assert result == "async success"
        assert cb.state == CircuitBreakerState.CLOSED


class TestErrorHandler:
    """Test comprehensive error handler."""
    
    @pytest.mark.asyncio
    async def test_error_handler_with_service_error(self):
        """Test error handler with ServiceError."""
        # Set up logging context for the test
        set_log_context(request_id="test-123")
        
        logger = logging.getLogger("test_handler")
        error_handler = create_error_handler(logger)
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "POST"
        request.url.path = "/api/test"
        request.state.request_id = "test-123"
        
        # Create service error
        error = ValidationError(
            "Invalid input data",
            error_code="VALIDATION_FAILED",
            user_message="Please check your input",
            details={"field": "email"}
        )
        
        # Handle error
        response = await error_handler(request, error)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 400
        
        # Check response content
        content = json.loads(response.body)
        assert content["error_code"] == "VALIDATION_FAILED"
        assert content["message"] == "Invalid input data"
        assert content["user_message"] == "Please check your input"
        assert content["category"] == "validation"
        assert content["severity"] == "low"
        assert content["details"] == {"field": "email"}
        assert content["request_id"] == "test-123"
        
        # Clean up
        clear_log_context()
    
    @pytest.mark.asyncio
    async def test_error_handler_with_http_exception(self):
        """Test error handler with HTTPException."""
        logger = logging.getLogger("test_handler")
        error_handler = create_error_handler(logger)
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "GET"
        request.url.path = "/api/users/123"
        request.state.request_id = "test-456"
        
        # Create HTTP exception
        error = HTTPException(status_code=404, detail="User not found")
        
        # Handle error
        response = await error_handler(request, error)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 404
        
        # Check response content
        content = json.loads(response.body)
        assert content["error_code"] == "HTTP_404"
        assert content["message"] == "User not found"
        assert content["category"] == "not_found"
        assert content["request_id"] == "test-456"
    
    @pytest.mark.asyncio
    async def test_error_handler_with_unexpected_exception(self):
        """Test error handler with unexpected exception."""
        logger = logging.getLogger("test_handler")
        error_handler = create_error_handler(logger)
        
        # Mock request
        request = Mock(spec=Request)
        request.method = "POST"
        request.url.path = "/api/process"
        request.state.request_id = "test-789"
        
        # Create unexpected exception
        error = RuntimeError("Unexpected runtime error")
        
        # Handle error
        response = await error_handler(request, error)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 500
        
        # Check response content
        content = json.loads(response.body)
        assert content["error_code"] == "INTERNAL_SERVER_ERROR"
        assert content["message"] == "An unexpected error occurred"
        assert content["category"] == "internal"
        assert content["severity"] == "critical"
        assert content["user_message"] == "Something went wrong. Please try again later."
        assert content["technical_message"] == "Unexpected runtime error"
        assert content["request_id"] == "test-789"


class TestErrorRecovery:
    """Test error recovery mechanisms."""
    
    def test_retry_after_header_handling(self):
        """Test retry_after handling in error responses."""
        error = RateLimitError(
            "Rate limit exceeded",
            retry_after=120,
            user_message="Please wait 2 minutes before trying again"
        )
        
        response = error.to_response()
        assert response.retry_after == 120
        assert "2 minutes" in response.user_message
    
    def test_error_categorization_for_recovery(self):
        """Test error categorization for different recovery strategies."""
        # Temporary errors that should be retried
        temp_errors = [
            RateLimitError("Rate limited"),
            ExternalServiceError("Service unavailable"),
            NetworkError("Connection timeout"),
            DatabaseError("Connection lost")
        ]
        
        for error in temp_errors:
            response = error.to_response()
            assert response.category in [
                ErrorCategory.RATE_LIMIT,
                ErrorCategory.EXTERNAL_SERVICE,
                ErrorCategory.NETWORK,
                ErrorCategory.DATABASE
            ]
            assert "try again" in response.user_message.lower()
        
        # Permanent errors that should not be retried
        perm_errors = [
            AuthenticationError("Invalid token"),
            AuthorizationError("Access denied"),
            ValidationError("Invalid format"),
            NotFoundError("Resource not found")
        ]
        
        for error in perm_errors:
            response = error.to_response()
            assert response.category in [
                ErrorCategory.AUTHENTICATION,
                ErrorCategory.AUTHORIZATION,
                ErrorCategory.VALIDATION,
                ErrorCategory.NOT_FOUND
            ]
            # These shouldn't suggest retrying
            assert "try again" not in response.user_message.lower() or "check" in response.user_message.lower()


# Import asyncio for async tests
import asyncio