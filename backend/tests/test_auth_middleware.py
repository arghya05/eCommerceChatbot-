"""
Unit tests for AuthMiddleware class.
"""
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse

from backend.middleware.auth_middleware import AuthMiddleware, get_auth_context, require_auth
from backend.models.auth import AuthContext
from backend.services.session_manager import SessionManager


@pytest.fixture
def mock_session_manager():
    """Create mock session manager."""
    manager = Mock(spec=SessionManager)
    manager.validate_session = AsyncMock()
    return manager


@pytest.fixture
def auth_middleware():
    """Create AuthMiddleware instance for testing."""
    return AuthMiddleware(
        app=Mock(),
        cookie_name="__Host-test-session",
        cookie_secure=True,
        cookie_samesite="lax"
    )


@pytest.fixture
def app_with_middleware(auth_middleware):
    """Create FastAPI app with auth middleware."""
    app = FastAPI()
    
    # Add middleware
    app.add_middleware(AuthMiddleware, 
                      cookie_name="__Host-test-session",
                      cookie_secure=False,  # For testing
                      cookie_samesite="lax")
    
    @app.get("/public")
    async def public_endpoint():
        return {"message": "public"}
    
    @app.get("/protected")
    async def protected_endpoint(request: Request):
        auth_context = get_auth_context(request)
        return {"user_id": auth_context.user_id if auth_context else None}
    
    @app.post("/csrf-protected")
    async def csrf_protected_endpoint(request: Request):
        auth_context = get_auth_context(request)
        return {"user_id": auth_context.user_id if auth_context else None}
    
    return app


class TestAuthMiddleware:
    """Test cases for AuthMiddleware."""
    
    def test_init_with_host_prefix_validation(self):
        """Test __Host- prefix validation."""
        # Valid __Host- configuration
        middleware = AuthMiddleware(
            app=Mock(),
            cookie_name="__Host-session",
            cookie_secure=True,
            cookie_domain=None
        )
        assert middleware.cookie_name == "__Host-session"
        
        # Invalid __Host- with insecure
        with pytest.raises(ValueError, match="__Host- prefix requires secure=True"):
            AuthMiddleware(
                app=Mock(),
                cookie_name="__Host-session",
                cookie_secure=False
            )
        
        # Invalid __Host- with domain
        with pytest.raises(ValueError, match="__Host- prefix requires domain=None"):
            AuthMiddleware(
                app=Mock(),
                cookie_name="__Host-session",
                cookie_secure=True,
                cookie_domain="example.com"
            )
    
    def test_is_public_path(self, auth_middleware):
        """Test public path detection."""
        # Exact matches
        assert auth_middleware._is_public_path("/")
        assert auth_middleware._is_public_path("/health")
        assert auth_middleware._is_public_path("/docs")
        assert auth_middleware._is_public_path("/auth/login")
        
        # Prefix matches
        assert auth_middleware._is_public_path("/static/css/style.css")
        assert auth_middleware._is_public_path("/assets/image.png")
        assert auth_middleware._is_public_path("/favicon.ico")
        
        # Non-public paths
        assert not auth_middleware._is_public_path("/api/protected")
        assert not auth_middleware._is_public_path("/ws/chat")
        assert not auth_middleware._is_public_path("/auth/logout")
    
    def test_extract_session_id(self, auth_middleware):
        """Test session ID extraction from cookies."""
        # Mock request with session cookie
        request = Mock(spec=Request)
        request.cookies = {"__Host-test-session": "test_session_123"}
        
        session_id = auth_middleware._extract_session_id(request)
        assert session_id == "test_session_123"
        
        # Mock request without session cookie
        request.cookies = {}
        session_id = auth_middleware._extract_session_id(request)
        assert session_id is None
    
    def test_requires_csrf_protection(self, auth_middleware):
        """Test CSRF protection requirement detection."""
        # Mock request
        request = Mock(spec=Request)
        request.url = Mock()
        
        # GET requests don't require CSRF protection
        request.method = "GET"
        request.url.path = "/auth/logout"
        assert not auth_middleware._requires_csrf_protection(request)
        
        # POST to protected path requires CSRF
        request.method = "POST"
        request.url.path = "/auth/logout"
        assert auth_middleware._requires_csrf_protection(request)
        
        request.url.path = "/api/voice-to-text"
        assert auth_middleware._requires_csrf_protection(request)
        
        # POST to non-protected path doesn't require CSRF
        request.url.path = "/api/other"
        assert not auth_middleware._requires_csrf_protection(request)
    
    def test_validate_csrf_token(self, auth_middleware):
        """Test CSRF token validation."""
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123456789"
        )
        
        # Mock request with valid CSRF token
        request = Mock(spec=Request)
        request.headers = {"X-CSRF-Token": "csrf_session123456789"[:20]}  # First 16 chars + prefix
        
        # This should pass (simplified validation)
        # Note: In the actual implementation, we use first 16 chars of session_id
        request.headers = {"X-CSRF-Token": f"csrf_{auth_context.session_id[:16]}"}
        assert auth_middleware._validate_csrf_token(request, auth_context)
        
        # Mock request with invalid CSRF token
        request.headers = {"X-CSRF-Token": "invalid_token"}
        assert not auth_middleware._validate_csrf_token(request, auth_context)
        
        # Mock request without CSRF token
        request.headers = {}
        assert not auth_middleware._validate_csrf_token(request, auth_context)
    
    def test_get_client_ip(self, auth_middleware):
        """Test client IP extraction."""
        # Mock request with X-Forwarded-For
        request = Mock(spec=Request)
        request.headers = {"X-Forwarded-For": "192.168.1.1, 10.0.0.1"}
        assert auth_middleware._get_client_ip(request) == "192.168.1.1"
        
        # Mock request with X-Real-IP
        request.headers = {"X-Real-IP": "192.168.1.2"}
        assert auth_middleware._get_client_ip(request) == "192.168.1.2"
        
        # Mock request with client attribute
        request.headers = {}
        request.client = Mock()
        request.client.host = "192.168.1.3"
        assert auth_middleware._get_client_ip(request) == "192.168.1.3"
        
        # Mock request without client info
        request.client = None
        assert auth_middleware._get_client_ip(request) == "unknown"
    
    def test_set_session_cookie(self, auth_middleware):
        """Test session cookie setting."""
        response = Mock(spec=Response)
        response.set_cookie = Mock()
        
        auth_middleware._set_session_cookie(response, "test_session_123")
        
        response.set_cookie.assert_called_once_with(
            key="__Host-test-session",
            value="test_session_123",
            httponly=True,
            secure=True,
            samesite="lax",
            path="/",
            max_age=86400
        )
    
    def test_clear_session_cookie(self, auth_middleware):
        """Test session cookie clearing."""
        response = Mock(spec=Response)
        response.delete_cookie = Mock()
        
        auth_middleware._clear_session_cookie(response)
        
        response.delete_cookie.assert_called_once_with(
            key="__Host-test-session",
            path="/",
            domain=None,
            secure=True,
            samesite="lax"
        )
    
    def test_add_security_headers(self, auth_middleware):
        """Test security headers addition."""
        response = Mock(spec=Response)
        response.headers = {}
        
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.scheme = "https"
        
        result = auth_middleware._add_security_headers(response, request)
        
        expected_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains"
        }
        
        for header, value in expected_headers.items():
            assert response.headers[header] == value
    
    def test_create_auth_error_response(self, auth_middleware):
        """Test authentication error response creation."""
        response = auth_middleware._create_auth_error_response("Test error", 401)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 401
        
        # Check response content
        content = response.body.decode()
        assert "AUTH_REQUIRED" in content
        assert "Test error" in content
    
    def test_get_csrf_token(self, auth_middleware):
        """Test CSRF token generation."""
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123456789"
        )
        
        csrf_token = auth_middleware.get_csrf_token(auth_context)
        expected_token = f"csrf_{auth_context.session_id[:16]}"
        
        assert csrf_token == expected_token
    
    @pytest.mark.asyncio
    async def test_dispatch_public_path(self, auth_middleware, mock_session_manager):
        """Test middleware dispatch for public paths."""
        # Mock request to public path
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/health"
        
        # Mock call_next
        call_next = AsyncMock()
        mock_response = Mock(spec=Response)
        mock_response.headers = {}
        call_next.return_value = mock_response
        
        with patch.object(auth_middleware, '_add_security_headers', return_value=mock_response):
            response = await auth_middleware.dispatch(request, call_next)
        
        # Should call next without authentication
        call_next.assert_called_once_with(request)
        assert response == mock_response
        
        # Should not validate session for public paths
        mock_session_manager.validate_session.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_dispatch_authenticated_request(self, auth_middleware, mock_session_manager):
        """Test middleware dispatch for authenticated requests."""
        # Mock authenticated request
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/protected"
        request.cookies = {"__Host-test-session": "valid_session_123"}
        request.state = Mock()
        
        # Mock valid session
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="valid_session_123"
        )
        
        with patch('backend.middleware.auth_middleware.session_manager', mock_session_manager):
            mock_session_manager.validate_session.return_value = auth_context
            
            # Mock call_next
            call_next = AsyncMock()
            mock_response = Mock(spec=Response)
            mock_response.headers = {}
            call_next.return_value = mock_response
            
            with patch.object(auth_middleware, '_add_security_headers', return_value=mock_response):
                with patch.object(auth_middleware, '_should_refresh_session', return_value=True):
                    with patch.object(auth_middleware, '_set_session_cookie'):
                        response = await auth_middleware.dispatch(request, call_next)
            
            # Should validate session
            mock_session_manager.validate_session.assert_called_once_with("valid_session_123")
            
            # Should attach auth context to request
            assert request.state.auth == auth_context
            
            # Should call next
            call_next.assert_called_once_with(request)
    
    @pytest.mark.asyncio
    async def test_dispatch_unauthenticated_request(self, auth_middleware, mock_session_manager):
        """Test middleware dispatch for unauthenticated requests."""
        # Mock unauthenticated request
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/protected"
        request.cookies = {}
        
        with patch('backend.middleware.auth_middleware.session_manager', mock_session_manager):
            mock_session_manager.validate_session.return_value = None
            
            response = await auth_middleware.dispatch(request, Mock())
            
            # Should return auth error
            assert isinstance(response, JSONResponse)
            assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_dispatch_csrf_protection(self, auth_middleware, mock_session_manager):
        """Test CSRF protection in middleware."""
        # Mock POST request to CSRF-protected endpoint
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/auth/logout"
        request.method = "POST"
        request.cookies = {"__Host-test-session": "valid_session_123"}
        request.headers = {}  # No CSRF token
        request.state = Mock()
        
        # Mock valid session
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="valid_session_123"
        )
        
        with patch('backend.middleware.auth_middleware.session_manager', mock_session_manager):
            mock_session_manager.validate_session.return_value = auth_context
            
            response = await auth_middleware.dispatch(request, Mock())
            
            # Should return CSRF error
            assert isinstance(response, JSONResponse)
            assert response.status_code == 403


class TestAuthDependencies:
    """Test authentication dependency functions."""
    
    def test_get_auth_context_with_auth(self):
        """Test get_auth_context with authenticated request."""
        request = Mock(spec=Request)
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        request.state = Mock()
        request.state.auth = auth_context
        
        result = get_auth_context(request)
        assert result == auth_context
    
    def test_get_auth_context_without_auth(self):
        """Test get_auth_context with unauthenticated request."""
        request = Mock(spec=Request)
        request.state = Mock()
        # No auth attribute
        
        result = get_auth_context(request)
        assert result is None
    
    @pytest.mark.asyncio
    async def test_require_auth_with_auth(self):
        """Test require_auth dependency with authenticated request."""
        request = Mock(spec=Request)
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        request.state = Mock()
        request.state.auth = auth_context
        
        result = await require_auth(request)
        assert result == auth_context
    
    @pytest.mark.asyncio
    async def test_require_auth_without_auth(self):
        """Test require_auth dependency with unauthenticated request."""
        from fastapi import HTTPException
        
        request = Mock(spec=Request)
        request.state = Mock()
        # No auth attribute
        
        with pytest.raises(HTTPException) as exc_info:
            await require_auth(request)
        
        assert exc_info.value.status_code == 401
        assert "Authentication required" in str(exc_info.value.detail)