"""
Unit tests for email service.
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from email.mime.multipart import MIMEMultipart

from services.email_service import EmailService, EmailConfig


class TestEmailService:
    """Test cases for EmailService."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.config = EmailConfig(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_username="test@example.com",
            smtp_password="test_password",
            use_tls=True,
            from_name="Test App"
        )
        self.email_service = EmailService(self.config)
    
    def test_email_config_creation(self):
        """Test email configuration creation."""
        config = EmailConfig(
            smtp_username="user@example.com",
            smtp_password="password123"
        )
        
        assert config.smtp_host == "smtp.gmail.com"
        assert config.smtp_port == 587
        assert config.smtp_username == "user@example.com"
        assert config.smtp_password == "password123"
        assert config.use_tls is True
        assert config.from_name == "Chat & Shop"
    
    def test_email_service_initialization(self):
        """Test email service initialization."""
        service = EmailService(self.config)
        
        assert service.config == self.config
        assert service.from_email == self.config.smtp_username
    
    def test_email_service_custom_from_email(self):
        """Test email service with custom from_email."""
        config = EmailConfig(
            smtp_username="user@example.com",
            smtp_password="password123",
            from_email="noreply@example.com"
        )
        service = EmailService(config)
        
        assert service.from_email == "noreply@example.com"
    
    def test_generate_verification_code_default_length(self):
        """Test verification code generation with default length."""
        code = self.email_service.generate_verification_code()
        
        assert len(code) == 6
        assert code.isdigit()
    
    def test_generate_verification_code_custom_length(self):
        """Test verification code generation with custom length."""
        code = self.email_service.generate_verification_code(length=8)
        
        assert len(code) == 8
        assert code.isdigit()
    
    def test_generate_verification_code_uniqueness(self):
        """Test that generated codes are unique."""
        codes = set()
        for _ in range(100):
            code = self.email_service.generate_verification_code()
            codes.add(code)
        
        # Should have generated many unique codes
        assert len(codes) > 50  # Very unlikely to have many duplicates
    
    def test_create_verification_email(self):
        """Test verification email creation."""
        email = "user@example.com"
        code = "123456"
        
        message = self.email_service.create_verification_email(email, code)
        
        assert isinstance(message, MIMEMultipart)
        assert message['Subject'] == "Verify Your Email - Chat & Shop"
        assert message['From'] == f"{self.config.from_name} <{self.config.smtp_username}>"
        assert message['To'] == email
        
        # Check that the message contains the code
        message_str = str(message)
        assert code in message_str
        assert "Chat & Shop" in message_str
    
    def test_create_verification_email_content(self):
        """Test verification email content structure."""
        email = "user@example.com"
        code = "654321"
        
        message = self.email_service.create_verification_email(email, code)
        
        # Should have both text and HTML parts
        parts = message.get_payload()
        assert len(parts) == 2
        
        # Check text part
        text_part = parts[0]
        assert text_part.get_content_type() == "text/plain"
        text_content = text_part.get_payload()
        assert code in text_content
        assert "15 minutes" in text_content
        
        # Check HTML part
        html_part = parts[1]
        assert html_part.get_content_type() == "text/html"
        html_content = html_part.get_payload(decode=True).decode('utf-8')
        assert code in html_content
        assert "15 minutes" in html_content
        assert "<html>" in html_content
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.send')
    async def test_send_verification_email_success(self, mock_send):
        """Test successful email sending."""
        mock_send.return_value = None  # aiosmtplib.send returns None on success
        
        email = "user@example.com"
        code = "123456"
        
        result = await self.email_service.send_verification_email(email, code)
        
        assert result is True
        mock_send.assert_called_once()
        
        # Check the call arguments
        call_args = mock_send.call_args
        message = call_args[0][0]
        kwargs = call_args[1]
        
        assert isinstance(message, MIMEMultipart)
        assert kwargs['hostname'] == self.config.smtp_host
        assert kwargs['port'] == self.config.smtp_port
        assert kwargs['start_tls'] == self.config.use_tls
        assert kwargs['username'] == self.config.smtp_username
        assert kwargs['password'] == self.config.smtp_password
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.send')
    async def test_send_verification_email_failure(self, mock_send):
        """Test email sending failure."""
        mock_send.side_effect = Exception("SMTP connection failed")
        
        email = "user@example.com"
        code = "123456"
        
        result = await self.email_service.send_verification_email(email, code)
        
        assert result is False
        mock_send.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.send')
    async def test_send_verification_email_with_code_generation_success(self, mock_send):
        """Test email sending with automatic code generation - success."""
        mock_send.return_value = None
        
        email = "user@example.com"
        
        result = await self.email_service.send_verification_email_with_code_generation(email)
        
        assert result is not None
        assert len(result) == 6
        assert result.isdigit()
        mock_send.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.send')
    async def test_send_verification_email_with_code_generation_failure(self, mock_send):
        """Test email sending with automatic code generation - failure."""
        mock_send.side_effect = Exception("SMTP connection failed")
        
        email = "user@example.com"
        
        result = await self.email_service.send_verification_email_with_code_generation(email)
        
        assert result is None
        mock_send.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.SMTP')
    async def test_connection_success(self, mock_smtp_class):
        """Test successful SMTP connection test."""
        mock_smtp = AsyncMock()
        mock_smtp_class.return_value = mock_smtp
        
        result = await self.email_service.test_connection()
        
        assert result is True
        mock_smtp.connect.assert_called_once()
        mock_smtp.login.assert_called_once_with(
            self.config.smtp_username,
            self.config.smtp_password
        )
        mock_smtp.quit.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.SMTP')
    async def test_connection_failure(self, mock_smtp_class):
        """Test SMTP connection test failure."""
        mock_smtp = AsyncMock()
        mock_smtp.connect.side_effect = Exception("Connection failed")
        mock_smtp_class.return_value = mock_smtp
        
        result = await self.email_service.test_connection()
        
        assert result is False
        mock_smtp.connect.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('services.email_service.aiosmtplib.SMTP')
    async def test_connection_login_failure(self, mock_smtp_class):
        """Test SMTP connection test with login failure."""
        mock_smtp = AsyncMock()
        mock_smtp.login.side_effect = Exception("Authentication failed")
        mock_smtp_class.return_value = mock_smtp
        
        result = await self.email_service.test_connection()
        
        assert result is False
        mock_smtp.connect.assert_called_once()
        mock_smtp.login.assert_called_once()
    
    def test_email_config_validation(self):
        """Test email configuration validation."""
        # Valid config
        config = EmailConfig(
            smtp_username="valid@example.com",
            smtp_password="password123"
        )
        assert config.smtp_username == "valid@example.com"
        
        # Test with all fields
        config = EmailConfig(
            smtp_host="custom.smtp.com",
            smtp_port=465,
            smtp_username="user@example.com",
            smtp_password="password123",
            use_tls=False,
            from_email="noreply@example.com",
            from_name="Custom App"
        )
        assert config.smtp_host == "custom.smtp.com"
        assert config.smtp_port == 465
        assert config.use_tls is False
        assert config.from_email == "noreply@example.com"
        assert config.from_name == "Custom App"