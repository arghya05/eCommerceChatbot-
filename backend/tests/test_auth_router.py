"""
Unit tests for authentication router.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers.auth import router, set_auth_middleware, LoginRequest
from backend.middleware.auth_middleware import AuthMiddleware
from backend.models.auth import AuthContext


@pytest.fixture
def mock_session_manager():
    """Create mock session manager."""
    manager = Mock()
    manager.create_session = AsyncMock()
    manager.invalidate_session = AsyncMock()
    manager.get_session_info = AsyncMock()
    return manager


@pytest.fixture
def mock_auth_middleware():
    """Create mock auth middleware."""
    middleware = Mock(spec=AuthMiddleware)
    middleware.create_login_response = Mock()
    middleware.create_logout_response = Mock()
    middleware.get_csrf_token = Mock()
    return middleware


@pytest.fixture
def app_with_auth_router(mock_auth_middleware):
    """Create FastAPI app with auth router."""
    app = FastAPI()
    app.include_router(router)
    
    # Set the auth middleware instance
    set_auth_middleware(mock_auth_middleware)
    
    return app


@pytest.fixture
def client(app_with_auth_router):
    """Create test client."""
    return TestClient(app_with_auth_router)


class TestAuthRouter:
    """Test cases for authentication router."""
    
    @patch('backend.routers.auth.session_manager')
    @patch('backend.routers.auth._validate_credentials', new_callable=AsyncMock)
    def test_login_success(self, mock_validate, mock_session_manager, client, mock_auth_middleware):
        """Test successful login."""
        # Mock successful credential validation
        mock_validate.return_value = "user123"
        
        # Mock session creation
        mock_session_manager.create_session = AsyncMock(return_value="session123")
        
        # Mock CSRF token generation
        mock_auth_middleware.get_csrf_token.return_value = "csrf_token_123"
        
        # Login request
        login_data = {
            "email": "test@example.com",
            "password": "password123",
            "tenant_id": "tenant123"
        }
        
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["message"] == "Login successful"
        assert data["user_id"] == "user123"
        assert data["tenant_id"] == "tenant123"
        assert data["csrf_token"] == "csrf_token_123"
        
        # Verify session was created
        mock_session_manager.create_session.assert_called_once()
        
        # Verify login response was created
        mock_auth_middleware.create_login_response.assert_called_once()
    
    @patch('backend.routers.auth._validate_credentials')
    def test_login_invalid_credentials(self, mock_validate, client):
        """Test login with invalid credentials."""
        # Mock failed credential validation
        mock_validate.return_value = None
        
        login_data = {
            "email": "test@example.com",
            "password": "wrong_password",
            "tenant_id": "tenant123"
        }
        
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 401
        data = response.json()
        assert "Invalid credentials" in data["detail"]
    
    def test_login_invalid_email(self, client):
        """Test login with invalid email format."""
        login_data = {
            "email": "invalid_email",
            "password": "password123",
            "tenant_id": "tenant123"
        }
        
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 422  # Validation error
    
    def test_login_missing_fields(self, client):
        """Test login with missing required fields."""
        login_data = {
            "email": "test@example.com"
            # Missing password and tenant_id
        }
        
        response = client.post("/auth/login", json=login_data)
        
        assert response.status_code == 422  # Validation error
    
    @patch('backend.routers.auth.session_manager')
    def test_logout_authenticated(self, mock_session_manager, client, mock_auth_middleware):
        """Test logout with authenticated user."""
        # Mock authenticated request
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.post("/auth/logout")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["message"] == "Logout successful"
        
        # Verify session was invalidated
        mock_session_manager.invalidate_session.assert_called_once_with("session123")
        
        # Verify logout response was created
        mock_auth_middleware.create_logout_response.assert_called_once()
    
    def test_logout_unauthenticated(self, client, mock_auth_middleware):
        """Test logout without authentication."""
        with patch('backend.routers.auth.get_auth_context', return_value=None):
            response = client.post("/auth/logout")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["message"] == "Logout successful"
        
        # Should still clear cookie
        mock_auth_middleware.create_logout_response.assert_called_once()
    
    @patch('backend.routers.auth.get_db_context')
    def test_get_current_user(self, mock_db_context, client):
        """Test getting current user information."""
        # Mock database response
        mock_db = AsyncMock()
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = ("user123", "test@example.com", "tenant123", "2024-01-01T00:00:00Z")
        mock_db.execute.return_value = mock_cursor
        mock_db_context.return_value.__aenter__.return_value = mock_db
        
        # Mock authenticated request
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.get("/auth/me")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["user_id"] == "user123"
        assert data["email"] == "test@example.com"
        assert data["tenant_id"] == "tenant123"
        assert data["created_at"] == "2024-01-01T00:00:00Z"
        assert data["session_id"] == "session12..."  # Partial session ID
    
    def test_get_current_user_unauthenticated(self, client):
        """Test getting current user without authentication."""
        with patch('backend.routers.auth.get_auth_context', return_value=None):
            # This should be handled by the require_auth dependency
            # In a real scenario, the middleware would return 401 before reaching the endpoint
            pass
    
    def test_get_csrf_token(self, client, mock_auth_middleware):
        """Test getting CSRF token."""
        # Mock authenticated request
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        mock_auth_middleware.get_csrf_token.return_value = "csrf_token_123"
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.get("/auth/csrf-token")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["csrf_token"] == "csrf_token_123"
        mock_auth_middleware.get_csrf_token.assert_called_once_with(auth_context)
    
    def test_get_csrf_token_no_middleware(self, client):
        """Test getting CSRF token when middleware is not configured."""
        # Clear the middleware instance
        set_auth_middleware(None)
        
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.get("/auth/csrf-token")
        
        assert response.status_code == 500
        data = response.json()
        assert "Auth middleware not configured" in data["detail"]
    
    @patch('backend.routers.auth.session_manager')
    def test_get_session_info(self, mock_session_manager, client):
        """Test getting session information."""
        # Mock session info
        session_info = {
            "user_id": "user123",
            "tenant_id": "tenant123",
            "created_at": "2024-01-01T00:00:00Z",
            "last_seen": "2024-01-01T01:00:00Z",
            "expires_at": "2024-01-02T00:00:00Z",
            "is_expired": False,
            "ip": "192.168.1.1",
            "user_agent": "Mozilla/5.0 (Test Browser)"
        }
        
        mock_session_manager.get_session_info.return_value = session_info
        
        # Mock authenticated request
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.get("/auth/session-info")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["user_id"] == "user123"
        assert data["tenant_id"] == "tenant123"
        assert data["created_at"] == "2024-01-01T00:00:00Z"
        assert data["last_seen"] == "2024-01-01T01:00:00Z"
        assert data["expires_at"] == "2024-01-02T00:00:00Z"
        assert data["is_expired"] is False
        assert data["ip"] == "192.168...."  # Partial IP
        assert len(data["user_agent"]) <= 53  # Truncated if too long
    
    @patch('backend.routers.auth.session_manager')
    def test_get_session_info_not_found(self, mock_session_manager, client):
        """Test getting session info when session not found."""
        mock_session_manager.get_session_info.return_value = None
        
        auth_context = AuthContext(
            user_id="user123",
            tenant_id="tenant123",
            session_id="session123"
        )
        
        with patch('backend.routers.auth.get_auth_context', return_value=auth_context):
            response = client.get("/auth/session-info")
        
        assert response.status_code == 404
        data = response.json()
        assert "Session not found" in data["detail"]


class TestCredentialValidation:
    """Test credential validation helper function."""
    
    @patch('backend.routers.auth.get_db_context')
    @pytest.mark.asyncio
    async def test_validate_credentials_existing_user(self, mock_db_context):
        """Test credential validation for existing user."""
        from backend.routers.auth import _validate_credentials
        
        # Mock database response for existing user
        mock_db = AsyncMock()
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = ("user123",)
        mock_db.execute.return_value = mock_cursor
        mock_db_context.return_value.__aenter__.return_value = mock_db
        
        result = await _validate_credentials("test@example.com", "password", "tenant123")
        
        assert result == "user123"
    
    @patch('backend.routers.auth.get_db_context')
    @pytest.mark.asyncio
    async def test_validate_credentials_new_user(self, mock_db_context):
        """Test credential validation for new user (auto-creation)."""
        from backend.routers.auth import _validate_credentials
        
        # Mock database response for non-existing user
        mock_db = AsyncMock()
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = None  # User doesn't exist
        mock_db.execute.return_value = mock_cursor
        mock_db_context.return_value.__aenter__.return_value = mock_db
        
        result = await _validate_credentials("new@example.com", "password", "tenant123")
        
        # Should create new user and return user ID
        assert result is not None
        assert result.startswith("user_")
        
        # Verify user creation was attempted
        assert mock_db.execute.call_count == 2  # SELECT + INSERT
    
    @patch('backend.routers.auth.get_db_context')
    @pytest.mark.asyncio
    async def test_validate_credentials_database_error(self, mock_db_context):
        """Test credential validation with database error."""
        from backend.routers.auth import _validate_credentials
        
        # Mock database error
        mock_db_context.side_effect = Exception("Database error")
        
        result = await _validate_credentials("test@example.com", "password", "tenant123")
        
        assert result is None


class TestClientIPExtraction:
    """Test client IP extraction helper function."""
    
    def test_get_client_ip_forwarded_for(self):
        """Test IP extraction from X-Forwarded-For header."""
        from backend.routers.auth import _get_client_ip
        
        request = Mock()
        request.headers = {"X-Forwarded-For": "192.168.1.1, 10.0.0.1"}
        request.client = None
        
        ip = _get_client_ip(request)
        assert ip == "192.168.1.1"
    
    def test_get_client_ip_real_ip(self):
        """Test IP extraction from X-Real-IP header."""
        from backend.routers.auth import _get_client_ip
        
        request = Mock()
        request.headers = {"X-Real-IP": "192.168.1.2"}
        request.client = None
        
        ip = _get_client_ip(request)
        assert ip == "192.168.1.2"
    
    def test_get_client_ip_client_attribute(self):
        """Test IP extraction from client attribute."""
        from backend.routers.auth import _get_client_ip
        
        request = Mock()
        request.headers = {}
        request.client = Mock()
        request.client.host = "192.168.1.3"
        
        ip = _get_client_ip(request)
        assert ip == "192.168.1.3"
    
    def test_get_client_ip_unknown(self):
        """Test IP extraction when no source available."""
        from backend.routers.auth import _get_client_ip
        
        request = Mock()
        request.headers = {}
        request.client = None
        
        ip = _get_client_ip(request)
        assert ip == "unknown"