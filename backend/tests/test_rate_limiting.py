"""
Tests for rate limiting functionality.

This module tests:
- Rate limiting middleware
- Rate limiter service
- Per-user and per-IP rate limiting
- WebSocket rate limiting
- Rate limit headers and responses
"""

import pytest
import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware

from services.rate_limiter import (
    RateLimiter, TokenBucket, SlidingWindowCounter, 
    RateLimitConfig, RateLimitType, check_rate_limit_for_request,
    check_websocket_rate_limit
)
from middleware.rate_limit_middleware import RateLimitMiddleware
from models.auth import AuthContext
from utils.errors import RateLimitError


class TestTokenBucket:
    """Test token bucket implementation."""
    
    @pytest.mark.asyncio
    async def test_token_bucket_basic_consumption(self):
        """Test basic token consumption."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0)
        
        # Should be able to consume tokens initially
        assert await bucket.consume(5) == True
        assert await bucket.consume(5) == True
        
        # Should not be able to consume more tokens
        assert await bucket.consume(1) == False
    
    @pytest.mark.asyncio
    async def test_token_bucket_refill(self):
        """Test token bucket refill over time."""
        bucket = TokenBucket(capacity=10, refill_rate=10.0)  # 10 tokens per second
        
        # Consume all tokens
        assert await bucket.consume(10) == True
        assert await bucket.consume(1) == False
        
        # Wait for refill
        await asyncio.sleep(0.2)  # 0.2 seconds = 2 tokens
        
        # Should be able to consume refilled tokens
        assert await bucket.consume(2) == True
        assert await bucket.consume(1) == False


class TestSlidingWindowCounter:
    """Test sliding window counter implementation."""
    
    @pytest.mark.asyncio
    async def test_sliding_window_basic(self):
        """Test basic sliding window functionality."""
        window = SlidingWindowCounter(window_size=60, max_requests=10)
        
        # Should allow requests up to limit
        for i in range(10):
            assert await window.add_request() == True
        
        # Should reject request over limit
        assert await window.add_request() == False
    
    @pytest.mark.asyncio
    async def test_sliding_window_expiry(self):
        """Test sliding window request expiry."""
        window = SlidingWindowCounter(window_size=1, max_requests=2)  # 1 second window
        
        # Add requests
        assert await window.add_request() == True
        assert await window.add_request() == True
        assert await window.add_request() == False
        
        # Wait for window to expire
        await asyncio.sleep(1.1)
        
        # Should allow new requests
        assert await window.add_request() == True
    
    def test_sliding_window_remaining(self):
        """Test remaining request calculation."""
        window = SlidingWindowCounter(window_size=60, max_requests=10)
        
        # Initially should have all requests available
        assert window.get_remaining() == 10
        
        # Add some requests
        window.requests = [time.time() - 30, time.time() - 20, time.time() - 10]
        assert window.get_remaining() == 7


class TestRateLimiter:
    """Test rate limiter service."""
    
    @pytest.fixture
    def rate_limiter(self):
        """Create rate limiter instance for testing."""
        return RateLimiter()
    
    @pytest.mark.asyncio
    async def test_rate_limiter_basic_check(self, rate_limiter):
        """Test basic rate limit checking."""
        # Should allow initial requests
        result = await rate_limiter.check_rate_limit(
            identifier="user123",
            limit_type=RateLimitType.PER_USER,
            config_name="http_general"
        )
        
        assert result.allowed == True
        assert result.remaining > 0
        assert result.reset_time > time.time()
    
    @pytest.mark.asyncio
    async def test_rate_limiter_combined_check(self, rate_limiter):
        """Test combined user and IP rate limiting."""
        result = await rate_limiter.check_combined_rate_limit(
            user_id="user123",
            ip_address="192.168.1.1",
            config_name="http_general"
        )
        
        assert result.allowed == True
        assert result.remaining > 0
    
    @pytest.mark.asyncio
    async def test_rate_limiter_custom_config(self, rate_limiter):
        """Test rate limiter with custom configuration."""
        custom_config = RateLimitConfig(
            requests_per_minute=5,
            requests_per_hour=50,
            burst_size=2
        )
        
        # Should allow requests up to limit
        for i in range(5):
            result = await rate_limiter.check_rate_limit(
                identifier="user123",
                limit_type=RateLimitType.PER_USER,
                custom_config=custom_config
            )
            assert result.allowed == True
        
        # Should reject next request
        result = await rate_limiter.check_rate_limit(
            identifier="user123",
            limit_type=RateLimitType.PER_USER,
            custom_config=custom_config
        )
        assert result.allowed == False
        assert result.retry_after > 0
    
    def test_rate_limiter_headers(self, rate_limiter):
        """Test rate limit header generation."""
        from services.rate_limiter import RateLimitResult
        
        result = RateLimitResult(
            allowed=True,
            remaining=10,
            reset_time=int(time.time()) + 60,
            retry_after=None
        )
        
        headers = rate_limiter.get_rate_limit_headers(result)
        
        assert "X-RateLimit-Remaining" in headers
        assert "X-RateLimit-Reset" in headers
        assert headers["X-RateLimit-Remaining"] == "10"
    
    def test_rate_limiter_stats(self, rate_limiter):
        """Test rate limiter statistics."""
        stats = rate_limiter.get_stats()
        
        assert "active_windows" in stats
        assert "active_buckets" in stats
        assert "configurations" in stats
        assert isinstance(stats["configurations"], list)


class TestRateLimitMiddleware:
    """Test rate limiting middleware."""
    
    @pytest.fixture
    def app_with_middleware(self):
        """Create FastAPI app with rate limiting middleware."""
        app = FastAPI()
        
        # Add rate limiting middleware
        app.add_middleware(RateLimitMiddleware)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "success"}
        
        @app.post("/auth/login")
        async def login_endpoint():
            return {"message": "login"}
        
        return app
    
    def test_rate_limit_middleware_exempt_paths(self, app_with_middleware):
        """Test that exempt paths are not rate limited."""
        client = TestClient(app_with_middleware)
        
        # Health endpoint should be exempt
        response = client.get("/health")
        # Should not have rate limit headers since it's exempt
        assert "X-RateLimit-Remaining" not in response.headers
    
    @patch('middleware.rate_limit_middleware.check_rate_limit_for_request')
    def test_rate_limit_middleware_headers(self, mock_check, app_with_middleware):
        """Test that rate limit headers are added to responses."""
        from services.rate_limiter import RateLimitResult
        
        # Mock successful rate limit check
        mock_check.return_value = RateLimitResult(
            allowed=True,
            remaining=59,
            reset_time=int(time.time()) + 60
        )
        
        client = TestClient(app_with_middleware)
        response = client.get("/test")
        
        assert response.status_code == 200
        assert "X-RateLimit-Remaining" in response.headers
        assert "X-RateLimit-Reset" in response.headers
    
    @patch('middleware.rate_limit_middleware.check_rate_limit_for_request')
    def test_rate_limit_middleware_blocked(self, mock_check, app_with_middleware):
        """Test that rate limited requests are blocked."""
        # Mock rate limit exceeded
        mock_check.side_effect = RateLimitError(
            "Rate limit exceeded",
            retry_after=60
        )
        
        client = TestClient(app_with_middleware)
        response = client.get("/test")
        
        assert response.status_code == 429
        assert "Retry-After" in response.headers
        
        response_data = response.json()
        assert response_data["error_code"] == "RATE_LIMIT_EXCEEDED"


class TestRateLimitIntegration:
    """Test rate limiting integration with authentication."""
    
    @pytest.mark.asyncio
    async def test_check_rate_limit_for_request_success(self):
        """Test successful rate limit check for HTTP request."""
        result = await check_rate_limit_for_request(
            user_id="user123",
            ip_address="192.168.1.1",
            endpoint_type="http_general"
        )
        
        # Should not raise exception and return result
        assert isinstance(result.allowed, bool)
        assert isinstance(result.remaining, int)
        assert isinstance(result.reset_time, int)
    
    @pytest.mark.asyncio
    async def test_check_websocket_rate_limit_success(self):
        """Test successful rate limit check for WebSocket."""
        result = await check_websocket_rate_limit(
            user_id="user123",
            ip_address="192.168.1.1"
        )
        
        # Should not raise exception and return result
        assert isinstance(result.allowed, bool)
        assert isinstance(result.remaining, int)
        assert isinstance(result.reset_time, int)
    
    @pytest.mark.asyncio
    async def test_rate_limit_error_details(self):
        """Test rate limit error contains proper details."""
        # Create a rate limiter with very low limits
        from services.rate_limiter import rate_limiter
        
        custom_config = RateLimitConfig(
            requests_per_minute=1,
            requests_per_hour=1,
            burst_size=1
        )
        
        # First request should succeed
        await rate_limiter.check_rate_limit(
            identifier="test_user",
            limit_type=RateLimitType.PER_USER,
            custom_config=custom_config
        )
        
        # Second request should fail
        with pytest.raises(RateLimitError) as exc_info:
            await check_rate_limit_for_request(
                user_id="test_user",
                ip_address="192.168.1.1",
                endpoint_type="http_general"
            )
        
        error = exc_info.value
        assert error.error_code == "RATE_LIMIT_EXCEEDED"
        assert error.retry_after is not None
        assert "user_id" in error.details
        assert "ip_address" in error.details


class TestRateLimitCleanup:
    """Test rate limiter cleanup functionality."""
    
    @pytest.mark.asyncio
    async def test_cleanup_task_lifecycle(self):
        """Test rate limiter cleanup task lifecycle."""
        rate_limiter = RateLimiter()
        
        # Start cleanup task
        rate_limiter.start_cleanup_task()
        assert rate_limiter.cleanup_task is not None
        assert not rate_limiter.cleanup_task.done()
        
        # Stop cleanup task
        await rate_limiter.stop_cleanup_task()
        assert rate_limiter.cleanup_task.done()
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_data(self):
        """Test cleanup of expired rate limit data."""
        rate_limiter = RateLimiter()
        
        # Add some test data
        from services.rate_limiter import SlidingWindowCounter
        
        # Add expired window
        expired_window = SlidingWindowCounter(window_size=1, max_requests=10)
        expired_window.requests = [time.time() - 120]  # 2 minutes ago
        rate_limiter.windows["expired_key"] = expired_window
        
        # Add active window
        active_window = SlidingWindowCounter(window_size=60, max_requests=10)
        active_window.requests = [time.time() - 30]  # 30 seconds ago
        rate_limiter.windows["active_key"] = active_window
        
        # Run cleanup
        await rate_limiter._cleanup_expired_data()
        
        # Expired window should be removed, active window should remain
        assert "expired_key" not in rate_limiter.windows
        assert "active_key" in rate_limiter.windows


class TestRateLimitConfiguration:
    """Test rate limit configuration and endpoint mapping."""
    
    def test_default_configurations(self):
        """Test default rate limit configurations."""
        rate_limiter = RateLimiter()
        
        # Check that default configurations exist
        assert "http_general" in rate_limiter.default_configs
        assert "http_auth" in rate_limiter.default_configs
        assert "websocket_messages" in rate_limiter.default_configs
        assert "voice_upload" in rate_limiter.default_configs
        
        # Check configuration structure
        config = rate_limiter.default_configs["http_general"]
        assert hasattr(config, 'requests_per_minute')
        assert hasattr(config, 'requests_per_hour')
        assert hasattr(config, 'burst_size')
    
    def test_endpoint_config_mapping(self):
        """Test endpoint to configuration mapping."""
        from middleware.rate_limit_middleware import RateLimitMiddleware
        
        # Create middleware without starting cleanup task
        with patch('services.rate_limiter.rate_limiter.start_cleanup_task'):
            middleware = RateLimitMiddleware(None)
        
        # Test specific endpoint mappings
        assert middleware._get_endpoint_config("/auth/login") == "http_auth"
        assert middleware._get_endpoint_config("/api/voice-to-text") == "voice_upload"
        assert middleware._get_endpoint_config("/some/other/endpoint") == "http_general"
    
    def test_exempt_path_checking(self):
        """Test exempt path checking."""
        from middleware.rate_limit_middleware import RateLimitMiddleware
        
        # Create middleware without starting cleanup task
        with patch('services.rate_limiter.rate_limiter.start_cleanup_task'):
            middleware = RateLimitMiddleware(None)
        
        # Test exempt paths
        assert middleware._is_exempt_path("/health") == True
        assert middleware._is_exempt_path("/docs") == True
        assert middleware._is_exempt_path("/static/file.css") == True
        
        # Test non-exempt paths
        assert middleware._is_exempt_path("/api/test") == False
        assert middleware._is_exempt_path("/auth/login") == False