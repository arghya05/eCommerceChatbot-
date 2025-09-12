"""
Security middleware for input validation, sanitization, and enhanced CSRF protection.

This middleware provides comprehensive security measures including:
- Input validation and sanitization
- Enhanced CSRF protection with proper token generation
- Request size limits
- Content type validation
- Security headers
"""

import logging
import re
import json
import hashlib
import secrets
from typing import Callable, Awaitable, Set, Optional, Dict, Any
from urllib.parse import unquote

from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from models.auth import AuthContext
from utils.errors import ValidationError, AuthorizationError

logger = logging.getLogger(__name__)


class SecurityMiddleware(BaseHTTPMiddleware):
    """
    Security middleware for input validation, sanitization, and CSRF protection.
    
    This middleware should be added after authentication middleware
    to access user context for CSRF token validation.
    """
    
    # Maximum request body size (10MB)
    MAX_BODY_SIZE = 10 * 1024 * 1024
    
    # Maximum URL length
    MAX_URL_LENGTH = 2048
    
    # Maximum header value length
    MAX_HEADER_LENGTH = 8192
    
    # Allowed content types for different endpoints
    ALLOWED_CONTENT_TYPES = {
        "/api/voice-to-text": [
            "multipart/form-data",
            "audio/webm",
            "audio/mpeg",
            "audio/wav",
            "audio/m4a",
            "audio/ogg",
            "audio/flac"
        ],
        "/auth/login": ["application/json"],
        "/auth/logout": ["application/json"],
        "default": ["application/json", "text/plain"]
    }
    
    # Paths that require CSRF protection (state-changing operations)
    CSRF_PROTECTED_PATHS: Set[str] = {
        "/auth/logout",
        "/cache/invalidate"
    }
    
    # Dangerous patterns to detect in input
    DANGEROUS_PATTERNS = [
        # SQL injection patterns
        r"(?i)(union\s+select|drop\s+table|delete\s+from|insert\s+into)",
        r"(?i)(\'\s*or\s*\'\d+\'\s*=\s*\'\d+|or\s+\d+\s*=\s*\d+)",
        r"(?i)(exec\s*\(|execute\s*\(|sp_executesql)",
        
        # XSS patterns
        r"(?i)(<script[^>]*>|</script>|javascript:|vbscript:)",
        r"(?i)(on\w+\s*=|<iframe|<object|<embed)",
        r"(?i)(expression\s*\(|@import|behaviour:)",
        
        # Path traversal patterns
        r"(\.\./|\.\.\\|%2e%2e%2f|%2e%2e%5c)",
        
        # Command injection patterns
        r"(?i)(;\s*rm\s|;\s*cat\s|;\s*ls\s|;\s*pwd|;\s*id\s)",
        r"(?i)(\|\s*nc\s|\|\s*netcat|\|\s*wget|\|\s*curl)",
        
        # LDAP injection patterns
        r"(\*\)|&\(|\|\(|\(\|)",
        
        # NoSQL injection patterns
        r"(?i)(\$where|\$ne|\$gt|\$lt|\$regex)"
    ]
    
    def __init__(self, app: ASGIApp):
        """
        Initialize security middleware.
        
        Args:
            app: ASGI application
        """
        super().__init__(app)
        
        # Compile regex patterns for performance
        self.compiled_patterns = [re.compile(pattern) for pattern in self.DANGEROUS_PATTERNS]
        
        logger.info("SecurityMiddleware initialized with input validation and CSRF protection")
    
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """
        Process request through security middleware.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware/handler in chain
            
        Returns:
            HTTP response with security measures applied
        """
        try:
            # Validate request size and structure
            await self._validate_request_structure(request)
            
            # Validate content type
            self._validate_content_type(request)
            
            # Validate and sanitize URL parameters
            await self._validate_url_parameters(request)
            
            # Validate headers
            self._validate_headers(request)
            
            # CSRF protection for state-changing operations
            if self._requires_csrf_protection(request):
                await self._validate_csrf_token(request)
            
            # Validate request body if present
            if request.method in ["POST", "PUT", "PATCH"]:
                await self._validate_request_body(request)
            
            # Process request
            response = await call_next(request)
            
            # Add additional security headers
            self._add_security_headers(response, request)
            
            return response
            
        except (ValidationError, AuthorizationError) as e:
            logger.warning(f"Security validation failed: {e}")
            return self._create_security_error_response(e)
        
        except Exception as e:
            logger.error(f"Error in security middleware: {e}", exc_info=True)
            return self._create_security_error_response(
                ValidationError(
                    "Security validation failed",
                    error_code="SECURITY_ERROR",
                    user_message="Request validation failed. Please check your input."
                )
            )
    
    async def _validate_request_structure(self, request: Request) -> None:
        """
        Validate basic request structure and size limits.
        
        Args:
            request: FastAPI request object
            
        Raises:
            ValidationError: If request structure is invalid
        """
        # Check URL length
        if len(str(request.url)) > self.MAX_URL_LENGTH:
            raise ValidationError(
                f"URL too long: {len(str(request.url))} > {self.MAX_URL_LENGTH}",
                error_code="URL_TOO_LONG",
                user_message="Request URL is too long."
            )
        
        # Check for null bytes in URL (security issue)
        if '\x00' in str(request.url):
            raise ValidationError(
                "Null byte detected in URL",
                error_code="INVALID_URL_FORMAT",
                user_message="Invalid characters in request URL."
            )
        
        # Validate HTTP method
        allowed_methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
        if request.method not in allowed_methods:
            raise ValidationError(
                f"Invalid HTTP method: {request.method}",
                error_code="INVALID_HTTP_METHOD",
                user_message="Invalid request method."
            )
    
    def _validate_content_type(self, request: Request) -> None:
        """
        Validate request content type.
        
        Args:
            request: FastAPI request object
            
        Raises:
            ValidationError: If content type is not allowed
        """
        if request.method in ["POST", "PUT", "PATCH"]:
            content_type = request.headers.get("content-type", "").lower()
            
            # Remove charset and other parameters
            content_type = content_type.split(";")[0].strip()
            
            # Get allowed content types for this endpoint
            path = request.url.path
            allowed_types = None
            
            for endpoint_path, types in self.ALLOWED_CONTENT_TYPES.items():
                if endpoint_path != "default" and path.startswith(endpoint_path):
                    allowed_types = types
                    break
            
            if allowed_types is None:
                allowed_types = self.ALLOWED_CONTENT_TYPES["default"]
            
            # Check if content type is allowed
            if content_type and not any(content_type.startswith(allowed) for allowed in allowed_types):
                raise ValidationError(
                    f"Content type '{content_type}' not allowed for {path}",
                    error_code="INVALID_CONTENT_TYPE",
                    user_message="Invalid content type for this endpoint.",
                    details={"allowed_types": allowed_types}
                )
    
    async def _validate_url_parameters(self, request: Request) -> None:
        """
        Validate and sanitize URL parameters.
        
        Args:
            request: FastAPI request object
            
        Raises:
            ValidationError: If URL parameters contain dangerous content
        """
        # Check query parameters
        for key, value in request.query_params.items():
            # Validate parameter name
            if not self._is_safe_parameter_name(key):
                raise ValidationError(
                    f"Invalid parameter name: {key}",
                    error_code="INVALID_PARAMETER_NAME",
                    user_message="Invalid parameter in request."
                )
            
            # Validate parameter value
            if isinstance(value, str):
                decoded_value = unquote(value)
                if self._contains_dangerous_patterns(decoded_value):
                    raise ValidationError(
                        f"Dangerous content detected in parameter '{key}'",
                        error_code="DANGEROUS_PARAMETER_CONTENT",
                        user_message="Invalid parameter content detected.",
                        details={"parameter": key}
                    )
        
        # Check path parameters
        path_parts = request.url.path.split("/")
        for part in path_parts:
            if part and self._contains_dangerous_patterns(unquote(part)):
                raise ValidationError(
                    "Dangerous content detected in URL path",
                    error_code="DANGEROUS_PATH_CONTENT",
                    user_message="Invalid characters in request path."
                )
    
    def _validate_headers(self, request: Request) -> None:
        """
        Validate request headers.
        
        Args:
            request: FastAPI request object
            
        Raises:
            ValidationError: If headers contain dangerous content
        """
        for name, value in request.headers.items():
            # Check header value length
            if len(value) > self.MAX_HEADER_LENGTH:
                raise ValidationError(
                    f"Header '{name}' too long: {len(value)} > {self.MAX_HEADER_LENGTH}",
                    error_code="HEADER_TOO_LONG",
                    user_message="Request header is too long."
                )
            
            # Check for dangerous patterns in certain headers
            if name.lower() in ["user-agent", "referer", "x-forwarded-for"]:
                if self._contains_dangerous_patterns(value):
                    logger.warning(f"Dangerous content detected in header '{name}': {value[:100]}")
                    # Don't block the request, just log it
    
    def _requires_csrf_protection(self, request: Request) -> bool:
        """
        Check if request requires CSRF protection.
        
        Args:
            request: FastAPI request object
            
        Returns:
            True if CSRF protection is required
        """
        # Only protect state-changing methods
        if request.method not in ["POST", "PUT", "PATCH", "DELETE"]:
            return False
        
        # Check if path requires CSRF protection
        path = request.url.path
        return any(path.startswith(protected_path) for protected_path in self.CSRF_PROTECTED_PATHS)
    
    async def _validate_csrf_token(self, request: Request) -> None:
        """
        Validate CSRF token from request headers.
        
        Args:
            request: FastAPI request object
            
        Raises:
            AuthorizationError: If CSRF token is invalid
        """
        # Get auth context
        auth_context = getattr(request.state, 'auth', None)
        if not auth_context:
            raise AuthorizationError(
                "CSRF protection requires authentication",
                error_code="CSRF_AUTH_REQUIRED",
                user_message="Authentication required for this action."
            )
        
        # Get CSRF token from header
        csrf_token = request.headers.get("X-CSRF-Token")
        if not csrf_token:
            raise AuthorizationError(
                "CSRF token missing",
                error_code="CSRF_TOKEN_MISSING",
                user_message="Security token missing. Please refresh the page and try again."
            )
        
        # Validate CSRF token
        expected_hashed_token = self._generate_csrf_token(auth_context)
        # Also accept the token format used by AuthMiddleware for compatibility
        expected_simple_token = f"csrf_{auth_context.session_id[:16]}"
        
        if not (
            secrets.compare_digest(csrf_token, expected_hashed_token) or
            secrets.compare_digest(csrf_token, expected_simple_token)
        ):
            raise AuthorizationError(
                "CSRF token validation failed",
                error_code="CSRF_TOKEN_INVALID",
                user_message="Security token invalid. Please refresh the page and try again."
            )
    
    async def _validate_request_body(self, request: Request) -> None:
        """
        Validate request body content.
        
        Args:
            request: FastAPI request object
            
        Raises:
            ValidationError: If request body contains dangerous content
        """
        content_type = request.headers.get("content-type", "").lower()
        
        # Only validate JSON bodies for now
        if content_type.startswith("application/json"):
            try:
                # Read body (this will be available to the handler via request.body())
                body = await request.body()
                
                # Check body size
                if len(body) > self.MAX_BODY_SIZE:
                    raise ValidationError(
                        f"Request body too large: {len(body)} > {self.MAX_BODY_SIZE}",
                        error_code="BODY_TOO_LARGE",
                        user_message="Request body is too large."
                    )
                
                if body:
                    # Parse JSON to validate structure
                    try:
                        json_data = json.loads(body)
                        self._validate_json_content(json_data)
                    except json.JSONDecodeError as e:
                        raise ValidationError(
                            f"Invalid JSON format: {e}",
                            error_code="INVALID_JSON",
                            user_message="Invalid JSON format in request body."
                        )
                    
                    # Check for dangerous patterns in raw body
                    body_str = body.decode('utf-8', errors='ignore')
                    if self._contains_dangerous_patterns(body_str):
                        raise ValidationError(
                            "Dangerous content detected in request body",
                            error_code="DANGEROUS_BODY_CONTENT",
                            user_message="Invalid content detected in request."
                        )
                        
            except UnicodeDecodeError:
                # If we can't decode the body, it might be binary data (like audio)
                # Skip validation for binary content
                pass
    
    def _validate_json_content(self, data: Any, path: str = "root") -> None:
        """
        Recursively validate JSON content for dangerous patterns.
        
        Args:
            data: JSON data to validate
            path: Current path in JSON structure
            
        Raises:
            ValidationError: If dangerous content is found
        """
        if isinstance(data, dict):
            for key, value in data.items():
                # Validate key
                if isinstance(key, str) and self._contains_dangerous_patterns(key):
                    raise ValidationError(
                        f"Dangerous content in JSON key at {path}.{key}",
                        error_code="DANGEROUS_JSON_KEY",
                        user_message="Invalid content in request data."
                    )
                
                # Recursively validate value
                self._validate_json_content(value, f"{path}.{key}")
        
        elif isinstance(data, list):
            for i, item in enumerate(data):
                self._validate_json_content(item, f"{path}[{i}]")
        
        elif isinstance(data, str):
            if self._contains_dangerous_patterns(data):
                raise ValidationError(
                    f"Dangerous content in JSON value at {path}",
                    error_code="DANGEROUS_JSON_VALUE",
                    user_message="Invalid content in request data."
                )
    
    def _is_safe_parameter_name(self, name: str) -> bool:
        """
        Check if parameter name is safe.
        
        Args:
            name: Parameter name
            
        Returns:
            True if safe, False otherwise
        """
        # Allow alphanumeric, underscore, hyphen, and dot
        return re.match(r'^[a-zA-Z0-9_.-]+$', name) is not None
    
    def _contains_dangerous_patterns(self, text: str) -> bool:
        """
        Check if text contains dangerous patterns.
        
        Args:
            text: Text to check
            
        Returns:
            True if dangerous patterns found
        """
        if not text:
            return False
        
        # Check against compiled patterns
        for pattern in self.compiled_patterns:
            if pattern.search(text):
                return True
        
        return False
    
    def _generate_csrf_token(self, auth_context: AuthContext) -> str:
        """
        Generate CSRF token for authenticated user.
        
        Args:
            auth_context: Authentication context
            
        Returns:
            CSRF token string
        """
        # Create token based on session ID and a secret
        # In production, use a proper secret key from environment
        secret_key = "csrf_secret_key_change_in_production"
        
        token_data = f"{auth_context.session_id}:{auth_context.user_id}:{secret_key}"
        return hashlib.sha256(token_data.encode()).hexdigest()[:32]
    
    def _add_security_headers(self, response: Response, request: Request) -> None:
        """
        Add additional security headers to response.
        
        Args:
            response: HTTP response
            request: HTTP request
        """
        # Add security headers if not already present
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        }
        
        for header, value in security_headers.items():
            if header not in response.headers:
                response.headers[header] = value
    
    def _create_security_error_response(self, error: Exception) -> JSONResponse:
        """
        Create security error response.
        
        Args:
            error: Security error
            
        Returns:
            JSONResponse with error details
        """
        from utils.errors import ServiceError
        
        if isinstance(error, ServiceError):
            error_response = error.to_response()
            status_code = 400 if isinstance(error, ValidationError) else 403
        else:
            # Fallback for non-ServiceError exceptions
            error_response = {
                "error_code": "SECURITY_ERROR",
                "message": "Security validation failed",
                "user_message": "Request validation failed. Please check your input.",
                "timestamp": "2024-01-01T00:00:00Z"
            }
            status_code = 400
        
        return JSONResponse(
            status_code=status_code,
            content=error_response.model_dump() if hasattr(error_response, 'model_dump') else error_response
        )


# Utility function to generate CSRF token for frontend
def generate_csrf_token_for_user(auth_context: AuthContext) -> str:
    """
    Generate CSRF token for authenticated user (utility function).
    
    Args:
        auth_context: Authentication context
        
    Returns:
        CSRF token string
    """
    middleware = SecurityMiddleware(None)
    return middleware._generate_csrf_token(auth_context)