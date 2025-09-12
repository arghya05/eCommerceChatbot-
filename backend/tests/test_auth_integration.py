"""
Integration tests for authentication service components.
"""
import pytest
from services.auth_service import create_auth_service
from services.email_service import EmailConfig


class TestAuthIntegration:
    """Integration tests for authentication components."""
    
    def test_create_auth_service(self):
        """Test that AuthService can be created with factory function."""
        email_config = EmailConfig(
            smtp_username="test@example.com",
            smtp_password="test_password"
        )
        
        auth_service = create_auth_service(email_config)
        
        assert auth_service is not None
        assert auth_service.password_service is not None
        assert auth_service.email_service is not None
        assert auth_service.session_manager is not None
        assert auth_service.auth_logger is not None
    
    def test_password_validation_integration(self):
        """Test password validation through AuthService."""
        email_config = EmailConfig(
            smtp_username="test@example.com",
            smtp_password="test_password"
        )
        
        auth_service = create_auth_service(email_config)
        
        # Test weak password
        result = auth_service.password_service.validate_strength("weak")
        assert result.is_valid is False
        
        # Test strong password
        result = auth_service.password_service.validate_strength("StrongPassword123!")
        assert result.is_valid is True
    
    def test_verification_code_generation(self):
        """Test verification code generation."""
        email_config = EmailConfig(
            smtp_username="test@example.com",
            smtp_password="test_password"
        )
        
        auth_service = create_auth_service(email_config)
        
        # Test default length
        code = auth_service._generate_verification_code()
        assert len(code) == 6
        assert code.isdigit()
        
        # Test custom length
        code_8 = auth_service._generate_verification_code(8)
        assert len(code_8) == 8
        assert code_8.isdigit()
        
        # Test uniqueness
        code2 = auth_service._generate_verification_code()
        assert code != code2