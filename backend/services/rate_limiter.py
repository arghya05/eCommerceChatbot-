"""
Rate limiting service with per-user and per-IP rate limiting for HTTP and WebSocket requests.

This module provides:
- Token bucket algorithm for rate limiting
- Per-user and per-IP rate limiting
- Redis-like in-memory storage with TTL
- Configurable rate limits for different endpoints
- Rate limit headers for client feedback
"""

import asyncio
import logging
import time
from typing import Dict, Optional, Tuple, NamedTuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

from utils.errors import RateLimitError

logger = logging.getLogger(__name__)


class RateLimitType(str, Enum):
    """Types of rate limits."""
    PER_USER = "per_user"
    PER_IP = "per_ip"
    PER_USER_IP = "per_user_ip"  # Combined user+IP limiting
    GLOBAL = "global"


@dataclass
class RateLimitConfig:
    """Configuration for rate limiting rules."""
    requests_per_minute: int
    requests_per_hour: int
    burst_size: int  # Maximum burst requests allowed
    window_size: int = 60  # Window size in seconds for sliding window


class RateLimitResult(NamedTuple):
    """Result of rate limit check."""
    allowed: bool
    remaining: int
    reset_time: int  # Unix timestamp when limit resets
    retry_after: Optional[int] = None  # Seconds to wait if rate limited


class TokenBucket:
    """
    Token bucket implementation for rate limiting.
    
    Uses token bucket algorithm which allows for burst traffic
    while maintaining average rate limits.
    """
    
    def __init__(self, capacity: int, refill_rate: float):
        """
        Initialize token bucket.
        
        Args:
            capacity: Maximum number of tokens (burst size)
            refill_rate: Tokens added per second
        """
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = float(capacity)
        self.last_refill = time.time()
        self.lock = asyncio.Lock()
    
    async def consume(self, tokens: int = 1) -> bool:
        """
        Try to consume tokens from bucket.
        
        Args:
            tokens: Number of tokens to consume
            
        Returns:
            True if tokens were consumed, False if not enough tokens
        """
        async with self.lock:
            now = time.time()
            
            # Add tokens based on time elapsed
            time_passed = now - self.last_refill
            self.tokens = min(
                self.capacity,
                self.tokens + (time_passed * self.refill_rate)
            )
            self.last_refill = now
            
            # Check if we have enough tokens
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            
            return False
    
    def get_tokens(self) -> float:
        """Get current number of tokens (for monitoring)."""
        return self.tokens


class SlidingWindowCounter:
    """
    Sliding window counter for more precise rate limiting.
    
    Maintains a sliding window of requests to provide
    more accurate rate limiting than fixed windows.
    """
    
    def __init__(self, window_size: int, max_requests: int):
        """
        Initialize sliding window counter.
        
        Args:
            window_size: Window size in seconds
            max_requests: Maximum requests in window
        """
        self.window_size = window_size
        self.max_requests = max_requests
        self.requests = []  # List of request timestamps
        self.lock = asyncio.Lock()
    
    async def add_request(self) -> bool:
        """
        Add a request and check if within limits.
        
        Returns:
            True if request is allowed, False if rate limited
        """
        async with self.lock:
            now = time.time()
            
            # Remove old requests outside window
            cutoff_time = now - self.window_size
            self.requests = [req_time for req_time in self.requests if req_time > cutoff_time]
            
            # Check if we're at the limit
            if len(self.requests) >= self.max_requests:
                return False
            
            # Add current request
            self.requests.append(now)
            return True
    
    def get_remaining(self) -> int:
        """Get remaining requests in current window."""
        now = time.time()
        cutoff_time = now - self.window_size
        current_requests = [req_time for req_time in self.requests if req_time > cutoff_time]
        return max(0, self.max_requests - len(current_requests))
    
    def get_reset_time(self) -> int:
        """Get timestamp when oldest request will expire."""
        if not self.requests:
            return int(time.time())
        
        oldest_request = min(self.requests)
        return int(oldest_request + self.window_size)


class RateLimiter:
    """
    Comprehensive rate limiting service with multiple strategies.
    
    Supports both token bucket and sliding window algorithms,
    with per-user, per-IP, and combined rate limiting.
    """
    
    def __init__(self):
        """Initialize rate limiter."""
        self.buckets: Dict[str, TokenBucket] = {}
        self.windows: Dict[str, SlidingWindowCounter] = {}
        self.cleanup_task: Optional[asyncio.Task] = None
        
        # Default rate limit configurations
        self.default_configs = {
            "http_general": RateLimitConfig(
                requests_per_minute=60,
                requests_per_hour=1000,
                burst_size=10
            ),
            "http_auth": RateLimitConfig(
                requests_per_minute=10,
                requests_per_hour=100,
                burst_size=3
            ),
            "websocket_messages": RateLimitConfig(
                requests_per_minute=30,
                requests_per_hour=500,
                burst_size=5
            ),
            "voice_upload": RateLimitConfig(
                requests_per_minute=10,
                requests_per_hour=50,
                burst_size=2
            )
        }
        
        logger.info("RateLimiter initialized with default configurations")
    
    def start_cleanup_task(self) -> None:
        """Start background cleanup task."""
        try:
            if self.cleanup_task is None or self.cleanup_task.done():
                self.cleanup_task = asyncio.create_task(self._cleanup_loop())
                logger.info("Rate limiter cleanup task started")
        except RuntimeError:
            # No event loop running, skip cleanup task (e.g., during testing)
            logger.debug("No event loop running, skipping cleanup task startup")
    
    async def stop_cleanup_task(self) -> None:
        """Stop background cleanup task."""
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
            logger.info("Rate limiter cleanup task stopped")
    
    async def check_rate_limit(
        self,
        identifier: str,
        limit_type: RateLimitType,
        config_name: str = "http_general",
        custom_config: Optional[RateLimitConfig] = None
    ) -> RateLimitResult:
        """
        Check if request is within rate limits.
        
        Args:
            identifier: User ID, IP address, or combined identifier
            limit_type: Type of rate limiting to apply
            config_name: Name of rate limit configuration to use
            custom_config: Custom rate limit configuration
            
        Returns:
            RateLimitResult with decision and metadata
        """
        config = custom_config or self.default_configs.get(config_name)
        if not config:
            logger.warning(f"Unknown rate limit config: {config_name}")
            config = self.default_configs["http_general"]
        
        # Create unique key for this rate limit
        key = f"{limit_type}:{config_name}:{identifier}"
        
        # Use sliding window for more accurate limiting
        if key not in self.windows:
            self.windows[key] = SlidingWindowCounter(
                window_size=config.window_size,
                max_requests=config.requests_per_minute
            )
        
        window = self.windows[key]
        allowed = await window.add_request()
        
        if allowed:
            remaining = window.get_remaining()
            reset_time = window.get_reset_time()
            
            logger.debug(f"Rate limit check passed for {identifier}: {remaining} remaining")
            
            return RateLimitResult(
                allowed=True,
                remaining=remaining,
                reset_time=reset_time
            )
        else:
            reset_time = window.get_reset_time()
            retry_after = max(1, reset_time - int(time.time()))
            
            logger.warning(f"Rate limit exceeded for {identifier}, retry after {retry_after}s")
            
            return RateLimitResult(
                allowed=False,
                remaining=0,
                reset_time=reset_time,
                retry_after=retry_after
            )
    
    async def check_combined_rate_limit(
        self,
        user_id: str,
        ip_address: str,
        config_name: str = "http_general",
        custom_config: Optional[RateLimitConfig] = None
    ) -> RateLimitResult:
        """
        Check rate limits for both user and IP, returning most restrictive result.
        
        Args:
            user_id: User identifier
            ip_address: Client IP address
            config_name: Name of rate limit configuration
            custom_config: Custom rate limit configuration
            
        Returns:
            Most restrictive RateLimitResult
        """
        # Check per-user limit
        user_result = await self.check_rate_limit(
            identifier=user_id,
            limit_type=RateLimitType.PER_USER,
            config_name=config_name,
            custom_config=custom_config
        )
        
        # Check per-IP limit
        ip_result = await self.check_rate_limit(
            identifier=ip_address,
            limit_type=RateLimitType.PER_IP,
            config_name=config_name,
            custom_config=custom_config
        )
        
        # Return most restrictive result
        if not user_result.allowed:
            return user_result
        elif not ip_result.allowed:
            return ip_result
        else:
            # Both allowed, return the one with fewer remaining requests
            if user_result.remaining <= ip_result.remaining:
                return user_result
            else:
                return ip_result
    
    def get_rate_limit_headers(self, result: RateLimitResult) -> Dict[str, str]:
        """
        Get HTTP headers for rate limit information.
        
        Args:
            result: Rate limit check result
            
        Returns:
            Dictionary of HTTP headers
        """
        headers = {
            "X-RateLimit-Remaining": str(result.remaining),
            "X-RateLimit-Reset": str(result.reset_time)
        }
        
        if result.retry_after:
            headers["Retry-After"] = str(result.retry_after)
        
        return headers
    
    async def _cleanup_loop(self) -> None:
        """Background task to clean up expired rate limit data."""
        while True:
            try:
                await asyncio.sleep(300)  # Clean up every 5 minutes
                await self._cleanup_expired_data()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in rate limiter cleanup: {e}", exc_info=True)
    
    async def _cleanup_expired_data(self) -> None:
        """Clean up expired rate limit data to prevent memory leaks."""
        now = time.time()
        expired_keys = []
        
        # Clean up sliding windows
        for key, window in self.windows.items():
            # Remove old requests
            cutoff_time = now - window.window_size
            window.requests = [req_time for req_time in window.requests if req_time > cutoff_time]
            
            # Mark empty windows for removal
            if not window.requests:
                expired_keys.append(key)
        
        # Remove expired windows
        for key in expired_keys:
            del self.windows[key]
        
        if expired_keys:
            logger.debug(f"Cleaned up {len(expired_keys)} expired rate limit windows")
    
    def get_stats(self) -> Dict[str, any]:
        """Get rate limiter statistics."""
        return {
            "active_windows": len(self.windows),
            "active_buckets": len(self.buckets),
            "configurations": list(self.default_configs.keys())
        }


# Global rate limiter instance
rate_limiter = RateLimiter()


async def check_rate_limit_for_request(
    user_id: str,
    ip_address: str,
    endpoint_type: str = "http_general"
) -> RateLimitResult:
    """
    Convenience function to check rate limits for HTTP requests.
    
    Args:
        user_id: User identifier
        ip_address: Client IP address
        endpoint_type: Type of endpoint (http_general, http_auth, etc.)
        
    Returns:
        RateLimitResult
        
    Raises:
        RateLimitError: If rate limit is exceeded
    """
    result = await rate_limiter.check_combined_rate_limit(
        user_id=user_id,
        ip_address=ip_address,
        config_name=endpoint_type
    )
    
    if not result.allowed:
        raise RateLimitError(
            f"Rate limit exceeded for user {user_id} from IP {ip_address}",
            error_code="RATE_LIMIT_EXCEEDED",
            retry_after=result.retry_after,
            user_message=f"Too many requests. Please wait {result.retry_after} seconds before trying again.",
            details={
                "user_id": user_id,
                "ip_address": ip_address[:8] + "..." if len(ip_address) > 8 else ip_address,
                "endpoint_type": endpoint_type,
                "retry_after": result.retry_after
            }
        )
    
    return result


async def check_websocket_rate_limit(
    user_id: str,
    ip_address: str
) -> RateLimitResult:
    """
    Convenience function to check rate limits for WebSocket messages.
    
    Args:
        user_id: User identifier
        ip_address: Client IP address
        
    Returns:
        RateLimitResult
        
    Raises:
        RateLimitError: If rate limit is exceeded
    """
    result = await rate_limiter.check_combined_rate_limit(
        user_id=user_id,
        ip_address=ip_address,
        config_name="websocket_messages"
    )
    
    if not result.allowed:
        raise RateLimitError(
            f"WebSocket rate limit exceeded for user {user_id}",
            error_code="WS_RATE_LIMIT_EXCEEDED",
            retry_after=result.retry_after,
            user_message="You're sending messages too quickly. Please slow down.",
            details={
                "user_id": user_id,
                "ip_address": ip_address[:8] + "..." if len(ip_address) > 8 else ip_address,
                "retry_after": result.retry_after
            }
        )
    
    return result