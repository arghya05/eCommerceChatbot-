"""
Authentication middleware for FastAPI to handle session validation and security.
"""
import logging
from typing import Optional, Set, Callable, Awaitable
from urllib.parse import urlparse

from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from services.session_manager import session_manager
from services.metrics_service import metrics_service
from models.auth import AuthContext

logger = logging.getLogger(__name__)


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Authentication middleware that validates sessions and implements OWASP security measures.
    """
    
    # Paths that don't require authentication
    PUBLIC_PATHS: Set[str] = {
        "/",
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/auth/login",
        "/auth/register",
        "/auth/verify-email",
        "/auth/resend-verification",
        "/ws/stats",
        "/api/voice-to-text/formats",
        "/api/voice-to-text",  # Allow voice-to-text for demo purposes
        "/monitoring/health",
        "/monitoring/health/live",
        "/monitoring/health/ready",
        "/monitoring/metrics/health"
    }
    
    # Paths that require CSRF protection (state-changing operations)
    CSRF_PROTECTED_PATHS: Set[str] = {
        "/auth/logout"
    }
    
    def __init__(self, 
                 app: ASGIApp,
                 cookie_name: str = "__Host-session",
                 cookie_domain: Optional[str] = None,
                 cookie_secure: bool = True,
                 cookie_samesite: str = "lax",
                 csrf_header_name: str = "X-CSRF-Token"):
        """
        Initialize AuthMiddleware with OWASP-compliant cookie settings.
        
        Args:
            app: ASGI application
            cookie_name: Name for session cookie (using __Host- prefix for security)
            cookie_domain: Cookie domain (None for current domain)
            cookie_secure: Whether cookie requires HTTPS
            cookie_samesite: SameSite attribute (strict/lax/none)
            csrf_header_name: Header name for CSRF token
        """
        super().__init__(app)
        self.cookie_name = cookie_name
        self.cookie_domain = cookie_domain
        self.cookie_secure = cookie_secure
        self.cookie_samesite = cookie_samesite
        self.csrf_header_name = csrf_header_name
        
        # Validate __Host- prefix requirements
        if cookie_name.startswith("__Host-"):
            if not cookie_secure:
                raise ValueError("__Host- prefix requires secure=True")
            if cookie_domain is not None:
                raise ValueError("__Host- prefix requires domain=None")
    
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """
        Process request through authentication middleware.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware/handler in chain
            
        Returns:
            HTTP response with security headers
        """
        # Skip authentication for public paths
        if self._is_public_path(request.url.path):
            response = await call_next(request)
            return self._add_security_headers(response, request)
        
        # Extract and validate session
        session_id = self._extract_session_id(request)
        auth_context = None
        
        if session_id:
            auth_context = await session_manager.validate_session(session_id)
            
            if auth_context:
                # Attach auth context to request state
                request.state.auth = auth_context
                # Record successful authentication
                metrics_service.record_auth_success(auth_context.tenant_id, auth_context.user_id)
                logger.debug(f"Authenticated request for user {auth_context.user_id} in tenant {auth_context.tenant_id}")
            else:
                # Record authentication failure
                metrics_service.record_auth_failure("invalid_session", self._get_client_ip(request))
                logger.warning(f"Invalid session attempted from {self._get_client_ip(request)}")
        
        # Check if authentication is required
        if not auth_context:
            # Record authentication failure for missing session
            metrics_service.record_auth_failure("missing_session", self._get_client_ip(request))
            
            # For API requests, return JSON error
            if request.url.path.startswith("/api/") or request.headers.get("accept", "").startswith("application/json"):
                return self._create_auth_error_response("Authentication required")
            
            # For web requests, redirect to login page
            from fastapi.responses import RedirectResponse
            login_url = f"/auth/login?redirect={request.url.path}"
            return RedirectResponse(url=login_url, status_code=302)
        
        # CSRF protection for state-changing operations
        if self._requires_csrf_protection(request):
            if not self._validate_csrf_token(request, auth_context):
                # Record CSRF failure
                metrics_service.record_auth_failure("csrf_validation_failed", self._get_client_ip(request))
                logger.warning(f"CSRF validation failed for user {auth_context.user_id}")
                return self._create_auth_error_response("CSRF token validation failed", status_code=403)
        
        # Process request
        try:
            response = await call_next(request)
            
            # Add security headers
            response = self._add_security_headers(response, request)
            
            # Refresh session cookie if needed
            if auth_context and self._should_refresh_session(request):
                self._set_session_cookie(response, session_id)
            
            return response
            
        except Exception as e:
            logger.error(f"Error processing authenticated request: {e}", exc_info=True)
            return self._create_auth_error_response("Internal server error", status_code=500)
    
    def _is_public_path(self, path: str) -> bool:
        """Check if path is public and doesn't require authentication."""
        # Exact match
        if path in self.PUBLIC_PATHS:
            return True
        
        # Pattern matching for static files, docs, etc.
        public_prefixes = ["/static/", "/assets/", "/favicon"]
        return any(path.startswith(prefix) for prefix in public_prefixes)
    
    def _extract_session_id(self, request: Request) -> Optional[str]:
        """Extract session ID from request cookies."""
        return request.cookies.get(self.cookie_name)
    
    def _requires_csrf_protection(self, request: Request) -> bool:
        """Check if request requires CSRF protection."""
        # Only protect state-changing methods
        if request.method not in ["POST", "PUT", "PATCH", "DELETE"]:
            return False
        
        # Check if path requires CSRF protection
        path = request.url.path
        return any(path.startswith(protected_path) for protected_path in self.CSRF_PROTECTED_PATHS)
    
    def _validate_csrf_token(self, request: Request, auth_context: AuthContext) -> bool:
        """
        Validate CSRF token from request headers.
        
        For now, we implement a simple token validation.
        In production, you might want to use more sophisticated CSRF tokens.
        """
        csrf_token = request.headers.get(self.csrf_header_name)
        
        if not csrf_token:
            return False
        
        # Simple validation: token should match session_id hash
        # In production, use proper CSRF token generation/validation
        expected_token = f"csrf_{auth_context.session_id[:16]}"
        return csrf_token == expected_token
    
    def _should_refresh_session(self, request: Request) -> bool:
        """Determine if session cookie should be refreshed."""
        # Refresh on every authenticated request to extend session
        return hasattr(request.state, 'auth')
    
    def _set_session_cookie(self, response: Response, session_id: str) -> None:
        """Set session cookie with OWASP-compliant attributes."""
        cookie_attributes = {
            "httponly": True,
            "secure": self.cookie_secure,
            "samesite": self.cookie_samesite,
            "path": "/",
            "max_age": 86400  # 24 hours in seconds
        }
        
        if self.cookie_domain:
            cookie_attributes["domain"] = self.cookie_domain
        
        response.set_cookie(
            key=self.cookie_name,
            value=session_id,
            **cookie_attributes
        )
    
    def _clear_session_cookie(self, response: Response) -> None:
        """Clear session cookie."""
        response.delete_cookie(
            key=self.cookie_name,
            path="/",
            domain=self.cookie_domain,
            secure=self.cookie_secure,
            samesite=self.cookie_samesite
        )
    
    def _get_client_ip(self, request: Request) -> str:
        """Get client IP address from request."""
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
    
    def _add_security_headers(self, response: Response, request: Request) -> Response:
        """Add security headers to response."""
        # Security headers for all responses
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
        }
        
        # Add HSTS header for HTTPS requests
        if request.url.scheme == "https":
            security_headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        for header, value in security_headers.items():
            response.headers[header] = value
        
        return response
    
    def _create_auth_error_response(self, message: str, status_code: int = 401) -> JSONResponse:
        """Create standardized authentication error response."""
        headers = {}
        if status_code == 401:
            headers["WWW-Authenticate"] = "Cookie"
            
        return JSONResponse(
            status_code=status_code,
            content={
                "error_code": "AUTH_REQUIRED" if status_code == 401 else "AUTH_FORBIDDEN",
                "message": message,
                "details": None
            },
            headers=headers
        )
    
    def create_login_response(self, response: Response, session_id: str) -> Response:
        """Helper method to create login response with session cookie."""
        self._set_session_cookie(response, session_id)
        return response
    
    def create_logout_response(self, response: Response) -> Response:
        """Helper method to create logout response clearing session cookie."""
        self._clear_session_cookie(response)
        return response
    
    def get_csrf_token(self, auth_context: AuthContext) -> str:
        """Generate CSRF token for authenticated user."""
        return f"csrf_{auth_context.session_id[:16]}"


# Utility function to get auth context from request
def get_auth_context(request: Request) -> Optional[AuthContext]:
    """
    Get authentication context from request state.
    
    Args:
        request: FastAPI request object
        
    Returns:
        AuthContext if authenticated, None otherwise
    """
    return getattr(request.state, 'auth', None)


# Dependency function for FastAPI routes
async def require_auth(request: Request) -> AuthContext:
    """
    FastAPI dependency that requires authentication.
    
    Args:
        request: FastAPI request object
        
    Returns:
        AuthContext for authenticated user
        
    Raises:
        HTTPException: If user is not authenticated
    """
    auth_context = get_auth_context(request)
    if not auth_context:
        raise HTTPException(status_code=401, detail="Authentication required")
    return auth_context


# Dependency function that can be used directly in FastAPI routes
async def get_current_auth_context(request: Request) -> AuthContext:
    """
    FastAPI dependency that requires authentication.
    
    Args:
        request: FastAPI request object
        
    Returns:
        AuthContext for authenticated user
        
    Raises:
        HTTPException: If user is not authenticated
    """
    return await require_auth(request)


# Optional dependency for routes that can work with or without auth
async def optional_auth(request: Request) -> Optional[AuthContext]:
    """
    FastAPI dependency for optional authentication.
    
    Args:
        request: FastAPI request object
        
    Returns:
        AuthContext if authenticated, None otherwise
    """
    return get_auth_context(request)