"""
Password hashing and validation service using bcrypt.
"""
import bcrypt
import re
from typing import Dict, List
from pydantic import BaseModel


class PasswordValidationResult(BaseModel):
    """Result of password strength validation."""
    is_valid: bool
    errors: List[str]
    score: int  # 0-100 strength score


class PasswordService:
    """Service for password hashing, verification, and strength validation."""
    
    def __init__(self, salt_rounds: int = 12):
        """
        Initialize password service.
        
        Args:
            salt_rounds: Number of salt rounds for bcrypt (default: 12)
        """
        self.salt_rounds = salt_rounds
    
    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt.
        
        Args:
            password: Plain text password to hash
            
        Returns:
            Hashed password as string
            
        Raises:
            ValueError: If password is empty or None
        """
        if not password:
            raise ValueError("Password cannot be empty")
        
        # Convert password to bytes
        password_bytes = password.encode('utf-8')
        
        # Generate salt and hash password
        salt = bcrypt.gensalt(rounds=self.salt_rounds)
        hashed = bcrypt.hashpw(password_bytes, salt)
        
        # Return as string
        return hashed.decode('utf-8')
    
    def verify_password(self, password: str, hashed_password: str) -> bool:
        """
        Verify a password against its hash.
        
        Args:
            password: Plain text password to verify
            hashed_password: Stored hash to verify against
            
        Returns:
            True if password matches hash, False otherwise
        """
        if not password or not hashed_password:
            return False
        
        try:
            password_bytes = password.encode('utf-8')
            hashed_bytes = hashed_password.encode('utf-8')
            return bcrypt.checkpw(password_bytes, hashed_bytes)
        except (ValueError, TypeError):
            return False
    
    def validate_strength(self, password: str) -> PasswordValidationResult:
        """
        Validate password strength according to security requirements.
        
        Args:
            password: Password to validate
            
        Returns:
            PasswordValidationResult with validation details
        """
        errors = []
        score = 0
        
        if not password:
            return PasswordValidationResult(
                is_valid=False,
                errors=["Password is required"],
                score=0
            )
        
        # Check minimum length (requirement: 8+ characters)
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long")
        else:
            score += 25
        
        # Check for uppercase letters
        if not re.search(r'[A-Z]', password):
            errors.append("Password must contain at least one uppercase letter")
        else:
            score += 20
        
        # Check for lowercase letters
        if not re.search(r'[a-z]', password):
            errors.append("Password must contain at least one lowercase letter")
        else:
            score += 20
        
        # Check for numbers
        if not re.search(r'\d', password):
            errors.append("Password must contain at least one number")
        else:
            score += 20
        
        # Check for special characters
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append("Password must contain at least one special character")
        else:
            score += 15
        
        # Bonus points for length
        if len(password) >= 12:
            score += 10
        elif len(password) >= 10:
            score += 5
        
        # Check for common patterns (reduce score)
        common_patterns = [
            r'123456',
            r'password',
            r'qwerty',
            r'abc123',
            r'admin'
        ]
        
        for pattern in common_patterns:
            if re.search(pattern, password.lower()):
                score = max(0, score - 20)
                errors.append("Password contains common patterns")
                break
        
        # Check for repeated characters
        if re.search(r'(.)\1{2,}', password):
            score = max(0, score - 10)
            errors.append("Password contains too many repeated characters")
        
        # Minimum requirement: 8+ characters (as per requirements)
        # For the basic requirement, we only enforce length
        is_valid = len(password) >= 8
        
        # But we still provide comprehensive feedback for better UX
        # Only show errors that prevent basic validation (length)
        validation_errors = []
        if len(password) < 8:
            validation_errors.append("Password must be at least 8 characters long")
        
        return PasswordValidationResult(
            is_valid=is_valid,
            errors=validation_errors,
            score=max(0, min(100, score))
        )