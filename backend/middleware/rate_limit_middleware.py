"""
Rate limiting middleware for FastAPI to enforce per-user and per-IP rate limits.

This middleware integrates with the authentication middleware to provide
comprehensive rate limiting for HTTP requests.
"""

import logging
from typing import Callable, Awaitable, Set, Optional
from urllib.parse import urlparse

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from services.rate_limiter import rate_limiter, RateLimitResult, check_rate_limit_for_request
from utils.errors import RateLimitError
from models.auth import AuthContext

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware that enforces per-user and per-IP rate limits.
    
    This middleware should be added after the authentication middleware
    so it can access the authenticated user context.
    """
    
    # Paths that are exempt from rate limiting
    EXEMPT_PATHS: Set[str] = {
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc"
    }
    
    # Rate limit configurations for different endpoint types
    ENDPOINT_CONFIGS = {
        # Authentication endpoints - stricter limits
        "/auth/login": "http_auth",
        "/auth/logout": "http_auth",
        "/auth/register": "http_auth",
        
        # Voice upload endpoints - moderate limits
        "/api/voice-to-text": "voice_upload",
        
        # General API endpoints - standard limits
        "default": "http_general"
    }
    
    def __init__(self, app: ASGIApp):
        """
        Initialize rate limiting middleware.
        
        Args:
            app: ASGI application
        """
        super().__init__(app)
        
        # Start rate limiter cleanup task
        rate_limiter.start_cleanup_task()
        
        logger.info("RateLimitMiddleware initialized")
    
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """
        Process request through rate limiting middleware.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware/handler in chain
            
        Returns:
            HTTP response with rate limit headers
        """
        # Skip rate limiting for exempt paths
        if self._is_exempt_path(request.url.path):
            return await call_next(request)
        
        # Skip rate limiting for OPTIONS requests (CORS preflight)
        if request.method == "OPTIONS":
            return await call_next(request)
        
        try:
            # Get client information
            client_ip = self._get_client_ip(request)
            
            # Get user information from auth context (if available)
            auth_context = getattr(request.state, 'auth', None)
            user_id = auth_context.user_id if auth_context else f"anonymous_{client_ip}"
            
            # Determine endpoint configuration
            endpoint_config = self._get_endpoint_config(request.url.path)
            
            # Check rate limits
            try:
                result = await check_rate_limit_for_request(
                    user_id=user_id,
                    ip_address=client_ip,
                    endpoint_type=endpoint_config
                )
                
                # Process request
                response = await call_next(request)
                
                # Add rate limit headers to response
                rate_limit_headers = rate_limiter.get_rate_limit_headers(result)
                for header, value in rate_limit_headers.items():
                    response.headers[header] = value
                
                return response
                
            except RateLimitError as e:
                # Rate limit exceeded
                logger.warning(
                    f"Rate limit exceeded for user {user_id} from IP {client_ip} "
                    f"on {request.method} {request.url.path}"
                )
                
                return self._create_rate_limit_response(e)
        
        except Exception as e:
            logger.error(f"Error in rate limiting middleware: {e}", exc_info=True)
            # Continue processing if rate limiting fails
            return await call_next(request)
    
    def _is_exempt_path(self, path: str) -> bool:
        """
        Check if path is exempt from rate limiting.
        
        Args:
            path: Request path
            
        Returns:
            True if exempt, False otherwise
        """
        # Exact match
        if path in self.EXEMPT_PATHS:
            return True
        
        # Pattern matching for static files, etc.
        exempt_prefixes = ["/static/", "/assets/", "/favicon"]
        return any(path.startswith(prefix) for prefix in exempt_prefixes)
    
    def _get_endpoint_config(self, path: str) -> str:
        """
        Get rate limit configuration for endpoint.
        
        Args:
            path: Request path
            
        Returns:
            Configuration name
        """
        # Check for exact matches first
        for endpoint_path, config in self.ENDPOINT_CONFIGS.items():
            if endpoint_path != "default" and path.startswith(endpoint_path):
                return config
        
        # Return default configuration
        return self.ENDPOINT_CONFIGS["default"]
    
    def _get_client_ip(self, request: Request) -> str:
        """
        Get client IP address from request.
        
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
    
    def _create_rate_limit_response(self, error: RateLimitError) -> JSONResponse:
        """
        Create rate limit error response.
        
        Args:
            error: RateLimitError instance
            
        Returns:
            JSONResponse with rate limit error
        """
        error_response = error.to_response()
        
        headers = {}
        if error.retry_after:
            headers["Retry-After"] = str(error.retry_after)
        
        return JSONResponse(
            status_code=429,
            content=error_response.model_dump(),
            headers=headers
        )


# Utility function to get rate limit status for monitoring
async def get_rate_limit_status(user_id: str, ip_address: str) -> dict:
    """
    Get current rate limit status for user and IP.
    
    Args:
        user_id: User identifier
        ip_address: Client IP address
        
    Returns:
        Dictionary with rate limit status
    """
    try:
        # Check different endpoint types
        status = {}
        
        for endpoint_type in ["http_general", "http_auth", "websocket_messages", "voice_upload"]:
            try:
                result = await rate_limiter.check_combined_rate_limit(
                    user_id=user_id,
                    ip_address=ip_address,
                    config_name=endpoint_type
                )
                
                status[endpoint_type] = {
                    "allowed": result.allowed,
                    "remaining": result.remaining,
                    "reset_time": result.reset_time,
                    "retry_after": result.retry_after
                }
                
            except Exception as e:
                status[endpoint_type] = {
                    "error": str(e)
                }
        
        return {
            "user_id": user_id,
            "ip_address": ip_address[:8] + "..." if len(ip_address) > 8 else ip_address,
            "status": status,
            "timestamp": "2024-01-01T00:00:00Z"  # Would use actual timestamp
        }
        
    except Exception as e:
        logger.error(f"Error getting rate limit status: {e}", exc_info=True)
        return {
            "error": "Failed to get rate limit status",
            "details": str(e)
        }