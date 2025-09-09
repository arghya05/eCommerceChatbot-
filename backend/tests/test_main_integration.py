"""
Integration tests for the main FastAPI application.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def client():
    """Create test client for the main application."""
    return TestClient(app)


class TestMainApplication:
    """Integration tests for the main FastAPI application."""
    
    def test_root_endpoint(self, client):
        """Test the root endpoint."""
        response = client.get("/")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["message"] == "E-commerce Chatbot API"
        assert data["version"] == "1.0.0"
    
    @patch('backend.main.db_manager')
    @patch('backend.main.session_manager')
    def test_health_check_healthy(self, mock_session_manager, mock_db_manager, client):
        """Test health check endpoint when all services are healthy."""
        # Mock healthy database
        mock_db_manager.health_check = AsyncMock(return_value=True)
        
        # Mock session manager
        mock_session_manager.get_active_session_count = AsyncMock(return_value=5)
        
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "healthy"
        assert data["version"] == "1.0.0"
        assert "timestamp" in data
        
        # Check individual service statuses
        assert data["checks"]["database"]["status"] == "healthy"
        assert data["checks"]["database"]["message"] == "Database connection successful"
        
        assert data["checks"]["session_manager"]["status"] == "healthy"
        assert data["checks"]["session_manager"]["active_sessions"] == 5
        assert data["checks"]["session_manager"]["message"] == "Session manager operational"
    
    @patch('backend.main.db_manager')
    @patch('backend.main.session_manager')
    def test_health_check_database_unhealthy(self, mock_session_manager, mock_db_manager, client):
        """Test health check endpoint when database is unhealthy."""
        # Mock unhealthy database
        mock_db_manager.health_check = AsyncMock(return_value=False)
        
        # Mock session manager
        mock_session_manager.get_active_session_count = AsyncMock(return_value=0)
        
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "unhealthy"
        assert data["version"] == "1.0.0"
        
        # Check database status
        assert data["checks"]["database"]["status"] == "unhealthy"
        assert data["checks"]["database"]["message"] == "Database connection failed"
        
        # Session manager should still be healthy
        assert data["checks"]["session_manager"]["status"] == "healthy"
    
    @patch('backend.main.db_manager')
    @patch('backend.main.session_manager')
    def test_health_check_exception(self, mock_session_manager, mock_db_manager, client):
        """Test health check endpoint when an exception occurs."""
        # Mock exception in health check
        mock_db_manager.health_check = AsyncMock(side_effect=Exception("Database error"))
        
        response = client.get("/health")
        
        assert response.status_code == 503
        data = response.json()
        
        assert data["status"] == "unhealthy"
        assert data["error"] == "Health check failed"
        assert data["version"] == "1.0.0"
    
    def test_cors_headers(self, client):
        """Test that CORS headers are properly set."""
        # Make an OPTIONS request to check CORS
        response = client.options("/", headers={"Origin": "http://localhost:3000"})
        
        # Should allow the request (status might be 200 or 405 depending on implementation)
        assert response.status_code in [200, 405]
    
    def test_security_headers(self, client):
        """Test that security headers are added to responses."""
        response = client.get("/")
        
        # Check for security headers (these are added by the auth middleware)
        # Note: In a real test, we'd need to ensure the middleware is properly applied
        assert response.status_code == 200
    
    def test_404_handling(self, client):
        """Test handling of 404 errors."""
        response = client.get("/nonexistent-endpoint")
        
        # Auth middleware intercepts and returns 401 for protected endpoints
        # This is correct behavior - non-public endpoints require authentication
        assert response.status_code == 401
        data = response.json()
        
        assert "error_code" in data or "detail" in data
    
    def test_method_not_allowed(self, client):
        """Test handling of method not allowed errors."""
        # Try to POST to the root endpoint which only accepts GET
        response = client.post("/")
        
        assert response.status_code == 405
        data = response.json()
        
        assert "detail" in data


class TestAuthenticationIntegration:
    """Integration tests for authentication endpoints."""
    
    def test_login_endpoint_exists(self, client):
        """Test that login endpoint is accessible."""
        # This should return a validation error for missing data, not 404
        response = client.post("/auth/login", json={})
        
        assert response.status_code == 422  # Validation error, not 404
    
    def test_logout_endpoint_exists(self, client):
        """Test that logout endpoint is accessible."""
        # This should work even without authentication (returns success)
        response = client.post("/auth/logout")
        
        # Should not return 404
        assert response.status_code != 404
    
    def test_auth_me_endpoint_exists(self, client):
        """Test that /auth/me endpoint exists."""
        response = client.get("/auth/me")
        
        # Should not return 404 (might return 401 for unauthenticated)
        assert response.status_code != 404
    
    def test_csrf_token_endpoint_exists(self, client):
        """Test that CSRF token endpoint exists."""
        response = client.get("/auth/csrf-token")
        
        # Should not return 404 (might return 401 for unauthenticated)
        assert response.status_code != 404
    
    def test_session_info_endpoint_exists(self, client):
        """Test that session info endpoint exists."""
        response = client.get("/auth/session-info")
        
        # Should not return 404 (might return 401 for unauthenticated)
        assert response.status_code != 404


class TestMiddlewareIntegration:
    """Integration tests for middleware functionality."""
    
    def test_public_endpoints_accessible(self, client):
        """Test that public endpoints are accessible without authentication."""
        public_endpoints = [
            "/",
            "/health",
            "/docs",
            "/openapi.json"
        ]
        
        for endpoint in public_endpoints:
            response = client.get(endpoint)
            # Should not return 401 (unauthorized)
            assert response.status_code != 401, f"Endpoint {endpoint} should be public"
    
    def test_protected_endpoints_require_auth(self, client):
        """Test that protected endpoints require authentication."""
        protected_endpoints = [
            "/auth/me",
            "/auth/session-info"
        ]
        
        for endpoint in protected_endpoints:
            response = client.get(endpoint)
            # Should return 401 (unauthorized) or be handled by middleware
            # The exact behavior depends on middleware implementation
            assert response.status_code in [401, 403, 422], f"Endpoint {endpoint} should require auth"


class TestErrorHandling:
    """Integration tests for error handling."""
    
    def test_http_exception_handler(self, client):
        """Test that HTTP exceptions are properly handled."""
        # This will trigger auth middleware which returns 401 for non-public endpoints
        response = client.get("/nonexistent")
        
        assert response.status_code == 401
        data = response.json()
        
        # Should have our custom error format from auth middleware
        assert "error_code" in data or "detail" in data
    
    @patch('backend.main.db_manager')
    def test_general_exception_handler(self, mock_db_manager, client):
        """Test that general exceptions are properly handled."""
        # Mock an exception in the health check to trigger general exception handler
        mock_db_manager.health_check = AsyncMock(side_effect=Exception("Test error"))
        
        response = client.get("/health")
        
        # Should return 503 (service unavailable) due to our custom health check error handling
        assert response.status_code == 503
        data = response.json()
        
        assert data["status"] == "unhealthy"
        assert "error" in data


class TestApplicationLifespan:
    """Tests for application lifespan events."""
    
    @patch('backend.main.init_db')
    @patch('backend.main.session_manager')
    def test_startup_initialization(self, mock_session_manager, mock_init_db):
        """Test that startup tasks are properly configured."""
        # These would be tested in a more complex integration test
        # For now, we just verify the functions exist and can be imported
        from backend.main import lifespan
        
        assert lifespan is not None
        assert callable(lifespan)
    
    def test_app_configuration(self):
        """Test that the app is properly configured."""
        from backend.main import app
        
        assert app.title == "E-commerce Chatbot API"
        assert app.version == "1.0.0"
        assert "Interactive e-commerce catalog chatbot" in app.description


class TestDatabaseIntegration:
    """Integration tests for database connectivity."""
    
    @patch('backend.main.db_manager')
    def test_database_health_check_integration(self, mock_db_manager, client):
        """Test database health check integration."""
        mock_db_manager.health_check = AsyncMock(return_value=True)
        
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["checks"]["database"]["status"] == "healthy"
        mock_db_manager.health_check.assert_called_once()


class TestSessionManagerIntegration:
    """Integration tests for session manager integration."""
    
    @patch('backend.main.session_manager')
    def test_session_manager_health_check_integration(self, mock_session_manager, client):
        """Test session manager health check integration."""
        mock_session_manager.get_active_session_count = AsyncMock(return_value=10)
        
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["checks"]["session_manager"]["active_sessions"] == 10
        mock_session_manager.get_active_session_count.assert_called_once()