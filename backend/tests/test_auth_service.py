"""
Unit tests for the AuthService class.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from services.auth_service import AuthService, UserRegistrationResult, LoginResult, EmailVerificationResult
from services.password_service import PasswordService
from services.email_service import EmailService, EmailConfig
from services.session_manager import SessionManager
from services.auth_logger import AuthLogger
from models.auth import AuthContext


@pytest.fixture
def password_service():
    """Create a password service for testing."""
    return PasswordService()


@pytest.fixture
def email_config():
    """Create email config for testing."""
    return EmailConfig(
        smtp_username="test@example.com",
        smtp_password="test_password"
    )


@pytest.fixture
def email_service(email_config):
    """Create a mock email service for testing."""
    service = EmailService(email_config)
    service.send_verification_email = AsyncMock(return_value=True)
    return service


@pytest.fixture
def session_manager():
    """Create a mock session manager for testing."""
    manager = SessionManager()
    manager.create_session = AsyncMock(return_value="test_session_id")
    return manager


@pytest.fixture
def auth_logger():
    """Create a mock auth logger for testing."""
    logger = MagicMock(spec=AuthLogger)
    return logger


@pytest.fixture
def auth_service(password_service, email_service, session_manager, auth_logger):
    """Create an AuthService instance for testing."""
    return AuthService(
        password_service=password_service,
        email_service=email_service,
        session_manager=session_manager,
        auth_logger=auth_logger
    )


class TestAuthService:
    """Test cases for AuthService."""
    
    @pytest.mark.asyncio
    async def test_register_user_success(self, auth_service):
        """Test successful user registration."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None  # Email doesn't exist
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.register_user(
                email="test@example.com",
                password="TestPassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is True
            assert result.user_id is not None
            assert result.requires_verification is True
            assert "Registration successful" in result.message
            
            # Verify auth logger was called
            auth_service.auth_logger.log_registration_attempt.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_register_user_weak_password(self, auth_service):
        """Test registration with weak password."""
        result = await auth_service.register_user(
            email="test@example.com",
            password="weak",
            tenant_id="test_tenant"
        )
        
        assert result.success is False
        assert result.requires_verification is False
        assert "Password validation failed" in result.message
        
        # Verify auth logger was called with failure
        auth_service.auth_logger.log_registration_attempt.assert_called_once()
        call_args = auth_service.auth_logger.log_registration_attempt.call_args
        assert call_args[1]['success'] is False
    
    @pytest.mark.asyncio
    async def test_register_user_email_exists(self, auth_service):
        """Test registration with existing email."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations - email exists
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = ("existing_user_id",)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.register_user(
                email="existing@example.com",
                password="TestPassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            assert result.requires_verification is False
            assert "already exists" in result.message
    
    @pytest.mark.asyncio
    async def test_verify_email_success(self, auth_service):
        """Test successful email verification."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            # Return future expiration time
            future_time = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (future_time,)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.verify_email(
                user_id="test_user_id",
                verification_code="123456"
            )
            
            assert result.success is True
            assert "verified successfully" in result.message
            
            # Verify auth logger was called
            auth_service.auth_logger.log_verification_attempt.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_verify_email_invalid_code(self, auth_service):
        """Test email verification with invalid code."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations - no matching code
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.verify_email(
                user_id="test_user_id",
                verification_code="invalid"
            )
            
            assert result.success is False
            assert "Invalid verification code" in result.message
    
    @pytest.mark.asyncio
    async def test_verify_email_expired_code(self, auth_service):
        """Test email verification with expired code."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            # Return past expiration time
            past_time = (datetime.utcnow() - timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (past_time,)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.verify_email(
                user_id="test_user_id",
                verification_code="123456"
            )
            
            assert result.success is False
            assert "expired" in result.message
            
            # Verify auth logger was called with expired flag
            auth_service.auth_logger.log_verification_attempt.assert_called_once()
            call_args = auth_service.auth_logger.log_verification_attempt.call_args
            assert call_args[1]['code_expired'] is True
    
    @pytest.mark.asyncio
    async def test_authenticate_user_success(self, auth_service):
        """Test successful user authentication."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            # Return user data with verified status
            password_hash = auth_service.password_service.hash_password("TestPassword123!")
            mock_cursor.fetchone.return_value = ("test_user_id", password_hash, True)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.authenticate_user(
                email="test@example.com",
                password="TestPassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is True
            assert result.auth_context is not None
            assert result.session_id == "test_session_id"
            assert "Login successful" in result.message
            
            # Verify session was created
            auth_service.session_manager.create_session.assert_called_once()
            
            # Verify auth logger was called
            auth_service.auth_logger.log_login_attempt.assert_called()
            auth_service.auth_logger.log_session_created.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_authenticate_user_invalid_credentials(self, auth_service):
        """Test authentication with invalid credentials."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations - no user found
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.authenticate_user(
                email="nonexistent@example.com",
                password="WrongPassword",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            assert "Invalid email or password" in result.message
            
            # Verify auth logger was called with failure
            auth_service.auth_logger.log_login_attempt.assert_called_once()
            call_args = auth_service.auth_logger.log_login_attempt.call_args
            assert call_args[1]['success'] is False
    
    @pytest.mark.asyncio
    async def test_authenticate_user_unverified_email(self, auth_service):
        """Test authentication with unverified email."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            # Return user data with unverified status
            password_hash = auth_service.password_service.hash_password("TestPassword123!")
            mock_cursor.fetchone.return_value = ("test_user_id", password_hash, False)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.authenticate_user(
                email="test@example.com",
                password="TestPassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            assert "verify your email" in result.message
    
    @pytest.mark.asyncio
    async def test_resend_verification_code_success(self, auth_service):
        """Test successful verification code resend."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            # Return user data with unverified status
            mock_cursor.fetchone.return_value = ("test_user_id", False)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.resend_verification_code(
                email="test@example.com",
                tenant_id="test_tenant"
            )
            
            assert result is True
            
            # Verify email was sent
            auth_service.email_service.send_verification_email.assert_called_once()
            
            # Verify auth logger was called
            auth_service.auth_logger.log_verification_code_resent.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_resend_verification_code_user_not_found(self, auth_service):
        """Test verification code resend for non-existent user."""
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations - no user found
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.resend_verification_code(
                email="nonexistent@example.com",
                tenant_id="test_tenant"
            )
            
            assert result is False
            
            # Verify auth logger was called with failure
            auth_service.auth_logger.log_verification_code_resent.assert_called_once()
            call_args = auth_service.auth_logger.log_verification_code_resent.call_args
            assert call_args[1]['success'] is False
    
    def test_generate_verification_code(self, auth_service):
        """Test verification code generation."""
        code = auth_service._generate_verification_code()
        
        assert len(code) == 6
        assert code.isdigit()
        
        # Test custom length
        code_8 = auth_service._generate_verification_code(8)
        assert len(code_8) == 8
        assert code_8.isdigit()
    
    def test_generate_user_id(self, auth_service):
        """Test user ID generation."""
        user_id = auth_service._generate_user_id()
        
        assert user_id.startswith("user_")
        assert len(user_id) > 5
        
        # Test uniqueness
        user_id_2 = auth_service._generate_user_id()
        assert user_id != user_id_2
    
    @pytest.mark.asyncio
    async def test_validate_password_strength(self, auth_service):
        """Test password strength validation."""
        # Test weak password
        result = await auth_service.validate_password_strength("weak")
        assert result.is_valid is False
        assert len(result.errors) > 0
        
        # Test strong password
        result = await auth_service.validate_password_strength("StrongPassword123!")
        assert result.is_valid is True
        assert len(result.errors) == 0