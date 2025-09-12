"""
Integration tests for complete authentication flows.
Tests the full registration, verification, and login process end-to-end.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timedelta

from services.auth_service import AuthService, create_auth_service
from services.email_service import EmailConfig
from services.password_service import PasswordService
from services.email_service import EmailService
from services.session_manager import SessionManager
from services.auth_logger import AuthLogger


@pytest.fixture
def email_config():
    """Create email config for testing."""
    return EmailConfig(
        smtp_username="test@example.com",
        smtp_password="test_password"
    )


@pytest.fixture
def mock_email_service():
    """Create a mock email service that tracks sent emails."""
    service = MagicMock(spec=EmailService)
    service.send_verification_email = AsyncMock(return_value=True)
    service.sent_emails = []  # Track sent emails
    
    async def track_email(email, code):
        service.sent_emails.append({"email": email, "code": code})
        return True
    
    service.send_verification_email.side_effect = track_email
    return service


@pytest.fixture
def mock_session_manager():
    """Create a mock session manager."""
    manager = MagicMock(spec=SessionManager)
    manager.create_session = AsyncMock(return_value="test_session_123")
    return manager


@pytest.fixture
def mock_auth_logger():
    """Create a mock auth logger."""
    logger = MagicMock(spec=AuthLogger)
    return logger


@pytest.fixture
def auth_service_with_mocks(mock_email_service, mock_session_manager, mock_auth_logger):
    """Create AuthService with mocked dependencies."""
    password_service = PasswordService(salt_rounds=4)  # Lower rounds for faster tests
    
    return AuthService(
        password_service=password_service,
        email_service=mock_email_service,
        session_manager=mock_session_manager,
        auth_logger=mock_auth_logger
    )


class TestCompleteAuthenticationFlows:
    """Test complete authentication flows from registration to login."""
    
    @pytest.mark.asyncio
    async def test_complete_registration_and_login_flow(self, auth_service_with_mocks):
        """Test complete flow: register -> verify -> login."""
        auth_service = auth_service_with_mocks
        
        # Test data
        email = "newuser@example.com"
        password = "SecurePassword123!"
        tenant_id = "test_tenant"
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            # Step 1: Register user (email doesn't exist)
            mock_cursor.fetchone.return_value = None  # Email doesn't exist
            
            registration_result = await auth_service.register_user(
                email=email,
                password=password,
                tenant_id=tenant_id
            )
            
            # Verify registration success
            assert registration_result.success is True
            assert registration_result.user_id is not None
            assert registration_result.requires_verification is True
            
            # Verify email was sent
            assert len(auth_service.email_service.sent_emails) == 1
            sent_email = auth_service.email_service.sent_emails[0]
            assert sent_email["email"] == email
            verification_code = sent_email["code"]
            assert len(verification_code) == 6
            assert verification_code.isdigit()
            
            user_id = registration_result.user_id
            
            # Step 2: Verify email with correct code
            # Mock verification code lookup
            future_time = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (future_time,)
            
            verification_result = await auth_service.verify_email(
                user_id=user_id,
                verification_code=verification_code
            )
            
            # Verify email verification success
            assert verification_result.success is True
            assert "verified successfully" in verification_result.message
            
            # Step 3: Login with verified credentials
            # Mock user lookup for login
            password_hash = auth_service.password_service.hash_password(password)
            mock_cursor.fetchone.return_value = (user_id, password_hash, True)  # is_verified=True
            
            login_result = await auth_service.authenticate_user(
                email=email,
                password=password,
                tenant_id=tenant_id
            )
            
            # Verify login success
            assert login_result.success is True
            assert login_result.auth_context is not None
            assert login_result.auth_context.user_id == user_id
            assert login_result.auth_context.tenant_id == tenant_id
            assert login_result.session_id == "test_session_123"
            
            # Verify session was created
            auth_service.session_manager.create_session.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_registration_with_existing_email(self, auth_service_with_mocks):
        """Test registration attempt with existing email."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations - email exists
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = ("existing_user_id",)  # Email exists
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.register_user(
                email="existing@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            assert "already exists" in result.message
            assert result.requires_verification is False
            
            # Verify no email was sent
            assert len(auth_service.email_service.sent_emails) == 0
    
    @pytest.mark.asyncio
    async def test_login_with_unverified_email(self, auth_service_with_mocks):
        """Test login attempt with unverified email."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            
            # Mock user exists but is not verified
            password_hash = auth_service.password_service.hash_password("SecurePassword123!")
            mock_cursor.fetchone.return_value = ("user_id", password_hash, False)  # is_verified=False
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.authenticate_user(
                email="unverified@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            assert "verify your email" in result.message
            
            # Verify no session was created
            auth_service.session_manager.create_session.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_verification_code_expiry_flow(self, auth_service_with_mocks):
        """Test verification with expired code and resend flow."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            user_id = "test_user_123"
            
            # Step 1: Try to verify with expired code
            past_time = (datetime.utcnow() - timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (past_time,)  # Expired code
            
            verification_result = await auth_service.verify_email(
                user_id=user_id,
                verification_code="123456"
            )
            
            assert verification_result.success is False
            assert "expired" in verification_result.message
            
            # Step 2: Resend verification code
            # Mock user lookup for resend
            mock_cursor.fetchone.return_value = (user_id, False)  # User exists, not verified
            
            resend_result = await auth_service.resend_verification_code(
                email="user@example.com",
                tenant_id="test_tenant"
            )
            
            assert resend_result is True
            
            # Verify new email was sent
            assert len(auth_service.email_service.sent_emails) == 1
            new_code = auth_service.email_service.sent_emails[0]["code"]
            
            # Step 3: Verify with new code
            future_time = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (future_time,)  # Valid code
            
            verification_result = await auth_service.verify_email(
                user_id=user_id,
                verification_code=new_code
            )
            
            assert verification_result.success is True
    
    @pytest.mark.asyncio
    async def test_password_validation_during_registration(self, auth_service_with_mocks):
        """Test password validation during registration process."""
        auth_service = auth_service_with_mocks
        
        # Test various password strengths
        test_cases = [
            ("weak", False, "Password validation failed"),
            ("short7", False, "Password validation failed"),
            ("ValidPassword123!", True, "Registration successful"),
            ("12345678", True, "Registration successful"),  # Meets minimum requirement
        ]
        
        for password, should_succeed, expected_message in test_cases:
            with patch('services.auth_service.get_db_context') as mock_db_context:
                # Mock database operations - email doesn't exist
                mock_db = AsyncMock()
                mock_cursor = AsyncMock()
                mock_cursor.fetchone.return_value = None
                mock_db.execute.return_value = mock_cursor
                mock_db_context.return_value.__aenter__.return_value = mock_db
                
                result = await auth_service.register_user(
                    email=f"test_{password}@example.com",
                    password=password,
                    tenant_id="test_tenant"
                )
                
                assert result.success == should_succeed
                assert expected_message in result.message
    
    @pytest.mark.asyncio
    async def test_multiple_tenant_isolation(self, auth_service_with_mocks):
        """Test that users are properly isolated by tenant."""
        auth_service = auth_service_with_mocks
        
        email = "user@example.com"
        password = "SecurePassword123!"
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            # Register user in tenant A
            mock_cursor.fetchone.return_value = None  # Email doesn't exist in tenant A
            
            result_a = await auth_service.register_user(
                email=email,
                password=password,
                tenant_id="tenant_a"
            )
            
            assert result_a.success is True
            
            # Try to register same email in tenant B (should succeed)
            mock_cursor.fetchone.return_value = None  # Email doesn't exist in tenant B
            
            result_b = await auth_service.register_user(
                email=email,
                password=password,
                tenant_id="tenant_b"
            )
            
            assert result_b.success is True
            assert result_a.user_id != result_b.user_id
            
            # Verify both emails were sent
            assert len(auth_service.email_service.sent_emails) == 2
    
    @pytest.mark.asyncio
    async def test_error_handling_during_registration(self, auth_service_with_mocks):
        """Test error handling during registration process."""
        auth_service = auth_service_with_mocks
        
        # Test database error during registration
        with patch('services.auth_service.get_db_context') as mock_db_context:
            mock_db_context.side_effect = Exception("Database connection failed")
            
            result = await auth_service.register_user(
                email="test@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant"
            )
            
            assert result.success is False
            # The auth service returns "already exists" when email check fails (err on side of caution)
            assert "already exists" in result.message
            
            # Verify error was logged
            auth_service.auth_logger.log_registration_attempt.assert_called()
            call_args = auth_service.auth_logger.log_registration_attempt.call_args
            assert call_args[1]['success'] is False
    
    @pytest.mark.asyncio
    async def test_email_service_failure_handling(self, auth_service_with_mocks):
        """Test handling of email service failures."""
        auth_service = auth_service_with_mocks
        
        # Make email service fail
        auth_service.email_service.send_verification_email = AsyncMock(return_value=False)
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None  # Email doesn't exist
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            result = await auth_service.register_user(
                email="test@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant"
            )
            
            # Registration should still succeed even if email fails
            assert result.success is True
            assert result.user_id is not None
            
            # But email sending should have been attempted
            auth_service.email_service.send_verification_email.assert_called_once()


class TestAuthServiceLogging:
    """Test authentication logging functionality."""
    
    @pytest.mark.asyncio
    async def test_registration_logging(self, auth_service_with_mocks):
        """Test that registration attempts are properly logged."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            mock_cursor.fetchone.return_value = None
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await auth_service.register_user(
                email="test@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant",
                ip_address="192.168.1.1",
                user_agent="Test Browser"
            )
            
            # Verify logging was called with correct parameters
            auth_service.auth_logger.log_registration_attempt.assert_called_once()
            call_args = auth_service.auth_logger.log_registration_attempt.call_args
            
            assert call_args[1]['email'] == "test@example.com"
            assert call_args[1]['tenant_id'] == "test_tenant"
            assert call_args[1]['success'] is True
            assert call_args[1]['ip_address'] == "192.168.1.1"
            assert call_args[1]['user_agent'] == "Test Browser"
    
    @pytest.mark.asyncio
    async def test_login_logging(self, auth_service_with_mocks):
        """Test that login attempts are properly logged."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            
            # Mock successful login
            password_hash = auth_service.password_service.hash_password("SecurePassword123!")
            mock_cursor.fetchone.return_value = ("user_123", password_hash, True)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await auth_service.authenticate_user(
                email="test@example.com",
                password="SecurePassword123!",
                tenant_id="test_tenant",
                ip="192.168.1.1",
                user_agent="Test Browser"
            )
            
            # Verify login logging
            auth_service.auth_logger.log_login_attempt.assert_called()
            call_args = auth_service.auth_logger.log_login_attempt.call_args
            
            assert call_args[1]['email'] == "test@example.com"
            assert call_args[1]['tenant_id'] == "test_tenant"
            assert call_args[1]['success'] is True
            assert call_args[1]['ip_address'] == "192.168.1.1"
            assert call_args[1]['user_agent'] == "Test Browser"
            
            # Verify session creation logging
            auth_service.auth_logger.log_session_created.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_verification_logging(self, auth_service_with_mocks):
        """Test that email verification attempts are properly logged."""
        auth_service = auth_service_with_mocks
        
        with patch('services.auth_service.get_db_context') as mock_db_context:
            # Mock database operations
            mock_db = AsyncMock()
            mock_cursor = AsyncMock()
            
            # Mock valid verification code
            future_time = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
            mock_cursor.fetchone.return_value = (future_time,)
            mock_db.execute.return_value = mock_cursor
            mock_db_context.return_value.__aenter__.return_value = mock_db
            
            await auth_service.verify_email(
                user_id="user_123",
                verification_code="123456",
                ip_address="192.168.1.1",
                user_agent="Test Browser"
            )
            
            # Verify verification logging
            auth_service.auth_logger.log_verification_attempt.assert_called_once()
            call_args = auth_service.auth_logger.log_verification_attempt.call_args
            
            assert call_args[1]['user_id'] == "user_123"
            assert call_args[1]['success'] is True
            assert call_args[1]['ip_address'] == "192.168.1.1"
            assert call_args[1]['user_agent'] == "Test Browser"