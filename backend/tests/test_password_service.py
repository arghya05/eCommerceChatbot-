"""
Unit tests for password service.
"""
import pytest
from services.password_service import PasswordService, PasswordValidationResult


class TestPasswordService:
    """Test cases for PasswordService."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.password_service = PasswordService(salt_rounds=4)  # Lower rounds for faster tests
    
    def test_hash_password_success(self):
        """Test successful password hashing."""
        password = "test_password_123"
        hashed = self.password_service.hash_password(password)
        
        # Hash should be different from original password
        assert hashed != password
        # Hash should be a string
        assert isinstance(hashed, str)
        # Hash should have bcrypt format
        assert hashed.startswith('$2b$')
    
    def test_hash_password_empty_raises_error(self):
        """Test that empty password raises ValueError."""
        with pytest.raises(ValueError, match="Password cannot be empty"):
            self.password_service.hash_password("")
        
        with pytest.raises(ValueError, match="Password cannot be empty"):
            self.password_service.hash_password(None)
    
    def test_verify_password_success(self):
        """Test successful password verification."""
        password = "test_password_123"
        hashed = self.password_service.hash_password(password)
        
        # Correct password should verify
        assert self.password_service.verify_password(password, hashed) is True
    
    def test_verify_password_failure(self):
        """Test password verification failure."""
        password = "test_password_123"
        wrong_password = "wrong_password_456"
        hashed = self.password_service.hash_password(password)
        
        # Wrong password should not verify
        assert self.password_service.verify_password(wrong_password, hashed) is False
    
    def test_verify_password_empty_inputs(self):
        """Test password verification with empty inputs."""
        password = "test_password_123"
        hashed = self.password_service.hash_password(password)
        
        # Empty password should return False
        assert self.password_service.verify_password("", hashed) is False
        assert self.password_service.verify_password(None, hashed) is False
        
        # Empty hash should return False
        assert self.password_service.verify_password(password, "") is False
        assert self.password_service.verify_password(password, None) is False
    
    def test_verify_password_invalid_hash(self):
        """Test password verification with invalid hash."""
        password = "test_password_123"
        invalid_hash = "invalid_hash_format"
        
        # Invalid hash should return False
        assert self.password_service.verify_password(password, invalid_hash) is False
    
    def test_validate_strength_minimum_length_valid(self):
        """Test password strength validation for minimum length requirement."""
        # 8+ characters should be valid (minimum requirement)
        result = self.password_service.validate_strength("12345678")
        assert result.is_valid is True
        assert len(result.errors) == 0
    
    def test_validate_strength_minimum_length_invalid(self):
        """Test password strength validation for insufficient length."""
        # Less than 8 characters should be invalid
        result = self.password_service.validate_strength("1234567")
        assert result.is_valid is False
        assert "Password must be at least 8 characters long" in result.errors
    
    def test_validate_strength_empty_password(self):
        """Test password strength validation for empty password."""
        result = self.password_service.validate_strength("")
        assert result.is_valid is False
        assert "Password is required" in result.errors
        assert result.score == 0
        
        result = self.password_service.validate_strength(None)
        assert result.is_valid is False
        assert "Password is required" in result.errors
        assert result.score == 0
    
    def test_validate_strength_comprehensive_strong_password(self):
        """Test password strength validation for strong password."""
        strong_password = "MyStr0ng!Pass"
        result = self.password_service.validate_strength(strong_password)
        
        assert result.is_valid is True
        assert len(result.errors) == 0
        assert result.score > 80  # Should have high score
    
    def test_validate_strength_comprehensive_weak_password(self):
        """Test password strength validation for weak password."""
        weak_password = "password123"  # Common pattern
        result = self.password_service.validate_strength(weak_password)
        
        # Should still be valid due to 8+ chars, but with warnings
        assert result.is_valid is True
        # Score should be lower due to common pattern
        assert result.score < 100
    
    def test_validate_strength_detailed_requirements(self):
        """Test detailed password strength requirements."""
        # Test various password combinations - all should be valid if 8+ chars
        test_cases = [
            ("abcdefgh", True),  # Only lowercase + length - valid
            ("ABCDEFGH", True),  # Only uppercase + length - valid
            ("Abcdefgh", True),  # Upper + lower + length - valid
            ("Abcdefg1", True),  # Upper + lower + number + length - valid
            ("Abcdefg!", True),  # Upper + lower + special + length - valid
            ("Abcdef1!", True),  # All requirements met - valid
            ("short", False),    # Too short - invalid
        ]
        
        for password, should_be_valid in test_cases:
            result = self.password_service.validate_strength(password)
            assert result.is_valid == should_be_valid
    
    def test_validate_strength_repeated_characters(self):
        """Test password strength validation for repeated characters."""
        password_with_repeats = "Aaaa1111!"
        result = self.password_service.validate_strength(password_with_repeats)
        
        # Should still be valid (meets 8+ char requirement)
        assert result.is_valid is True
        # Should have no validation errors (only length is enforced)
        assert len(result.errors) == 0
        # But score should be reduced due to repeated characters
        assert result.score < 100
    
    def test_validate_strength_length_bonus(self):
        """Test password strength scoring for length bonus."""
        short_password = "abcdef12"  # 8 chars, basic
        medium_password = "abcdefgh12"  # 10 chars, basic  
        long_password = "abcdefghij12"  # 12 chars, basic
        
        short_result = self.password_service.validate_strength(short_password)
        medium_result = self.password_service.validate_strength(medium_password)
        long_result = self.password_service.validate_strength(long_password)
        
        # All should be valid
        assert short_result.is_valid is True
        assert medium_result.is_valid is True
        assert long_result.is_valid is True
        
        # Longer passwords should have higher scores due to length bonus
        assert long_result.score >= medium_result.score
        assert medium_result.score >= short_result.score
    
    def test_different_salt_rounds(self):
        """Test password service with different salt rounds."""
        service_low = PasswordService(salt_rounds=4)
        service_high = PasswordService(salt_rounds=6)
        
        password = "test_password_123"
        
        hash_low = service_low.hash_password(password)
        hash_high = service_high.hash_password(password)
        
        # Both should verify correctly
        assert service_low.verify_password(password, hash_low) is True
        assert service_high.verify_password(password, hash_high) is True
        
        # Hashes should be different due to different salt rounds
        assert hash_low != hash_high
    
    def test_password_validation_result_model(self):
        """Test PasswordValidationResult model."""
        result = PasswordValidationResult(
            is_valid=True,
            errors=[],
            score=85
        )
        
        assert result.is_valid is True
        assert result.errors == []
        assert result.score == 85
        
        # Test model serialization
        result_dict = result.model_dump()
        assert result_dict["is_valid"] is True
        assert result_dict["errors"] == []
        assert result_dict["score"] == 85