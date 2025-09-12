"""
Authentication service for user registration, login, and email verification.
"""
import secrets
import string
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import logging
from pydantic import BaseModel, EmailStr

from database import get_db_context
from models.auth import AuthContext, User
from services.password_service import PasswordService, PasswordValidationResult
from services.email_service import EmailService, EmailConfig
from services.session_manager import SessionManager
from services.auth_logger import AuthLogger

logger = logging.getLogger(__name__)


class UserRegistrationResult(BaseModel):
    """Result of user registration attempt."""
    success: bool
    user_id: Optional[str] = None
    message: str
    requires_verification: bool = True


class LoginResult(BaseModel):
    """Result of login attempt."""
    success: bool
    auth_context: Optional[AuthContext] = None
    message: str
    session_id: Optional[str] = None


class EmailVerificationResult(BaseModel):
    """Result of email verification attempt."""
    success: bool
    message: str


class AuthService:
    """Core authentication service handling registration, login, and verification."""
    
    def __init__(self, 
                 password_service: PasswordService,
                 email_service: EmailService,
                 session_manager: SessionManager,
                 auth_logger: AuthLogger,
                 verification_code_expiry_minutes: int = 15):
        """
        Initialize authentication service.
        
        Args:
            password_service: Service for password hashing and validation
            email_service: Service for sending verification emails
            session_manager: Service for managing user sessions
            auth_logger: Logger for authentication events
            verification_code_expiry_minutes: Expiry time for verification codes
        """
        self.password_service = password_service
        self.email_service = email_service
        self.session_manager = session_manager
        self.auth_logger = auth_logger
        self.verification_expiry = timedelta(minutes=verification_code_expiry_minutes)
    
    def _generate_user_id(self) -> str:
        """Generate a unique user ID."""
        return f"user_{secrets.token_urlsafe(16)}"
    
    def _generate_verification_id(self) -> str:
        """Generate a unique verification record ID."""
        return f"verify_{secrets.token_urlsafe(16)}"
    
    def _generate_verification_code(self, length: int = 6) -> str:
        """
        Generate a random numeric verification code.
        
        Args:
            length: Length of the verification code
            
        Returns:
            Random numeric verification code
        """
        return ''.join(secrets.choice(string.digits) for _ in range(length))
    
    async def _check_email_exists(self, email: str, tenant_id: str) -> bool:
        """
        Check if email already exists for the given tenant.
        
        Args:
            email: Email address to check
            tenant_id: Tenant ID to check within
            
        Returns:
            True if email exists, False otherwise
        """
        try:
            async with get_db_context() as db:
                cursor = await db.execute("""
                    SELECT id FROM users 
                    WHERE email = ? AND tenant_id = ?
                """, (email.lower(), tenant_id))
                
                result = await cursor.fetchone()
                return result is not None
                
        except Exception as e:
            logger.error(f"Error checking email existence: {e}", exc_info=True)
            return True  # Err on the side of caution
    
    async def _create_user_record(self, 
                                 email: str, 
                                 password_hash: str, 
                                 tenant_id: str) -> str:
        """
        Create a new user record in the database.
        
        Args:
            email: User's email address
            password_hash: Hashed password
            tenant_id: Tenant ID
            
        Returns:
            Generated user ID
            
        Raises:
            Exception: If user creation fails
        """
        user_id = self._generate_user_id()
        now = datetime.utcnow()
        
        async with get_db_context() as db:
            await db.execute("""
                INSERT INTO users (id, email, password_hash, tenant_id, 
                                 is_verified, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, email.lower(), password_hash, tenant_id, 
                 False, now, now))
            await db.commit()
        
        return user_id
    
    async def _store_verification_code(self, 
                                     user_id: str, 
                                     verification_code: str) -> None:
        """
        Store verification code in the database.
        
        Args:
            user_id: User ID
            verification_code: Generated verification code
        """
        verification_id = self._generate_verification_id()
        now = datetime.utcnow()
        expires_at = now + self.verification_expiry
        
        async with get_db_context() as db:
            # Clean up any existing verification codes for this user
            await db.execute("""
                DELETE FROM email_verifications WHERE user_id = ?
            """, (user_id,))
            
            # Insert new verification code
            await db.execute("""
                INSERT INTO email_verifications (id, user_id, verification_code, 
                                               expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (verification_id, user_id, verification_code, expires_at, now))
            await db.commit()
    
    async def register_user(self, 
                          email: str, 
                          password: str, 
                          tenant_id: str = "default",
                          ip_address: Optional[str] = None,
                          user_agent: Optional[str] = None) -> UserRegistrationResult:
        """
        Register a new user with email and password.
        
        Args:
            email: User's email address
            password: Plain text password
            tenant_id: Tenant ID (defaults to "default")
            ip_address: Client IP address
            user_agent: Client user agent string
            
        Returns:
            UserRegistrationResult with registration outcome
        """
        try:
            # Normalize email
            email = email.lower().strip()
            
            # Validate password strength
            password_validation = self.password_service.validate_strength(password)
            if not password_validation.is_valid:
                error_msg = f"Password validation failed: {', '.join(password_validation.errors)}"
                self.auth_logger.log_registration_attempt(
                    email=email,
                    tenant_id=tenant_id,
                    success=False,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    error_message=error_msg
                )
                return UserRegistrationResult(
                    success=False,
                    message=error_msg,
                    requires_verification=False
                )
            
            # Check if email already exists
            if await self._check_email_exists(email, tenant_id):
                error_msg = "An account with this email address already exists"
                self.auth_logger.log_registration_attempt(
                    email=email,
                    tenant_id=tenant_id,
                    success=False,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    error_message=error_msg
                )
                return UserRegistrationResult(
                    success=False,
                    message=error_msg,
                    requires_verification=False
                )
            
            # Hash password
            password_hash = self.password_service.hash_password(password)
            
            # Create user record
            user_id = await self._create_user_record(email, password_hash, tenant_id)
            
            # Generate and store verification code
            verification_code = self._generate_verification_code()
            await self._store_verification_code(user_id, verification_code)
            
            # Send verification email
            email_sent = await self.email_service.send_verification_email(email, verification_code)
            
            if not email_sent:
                logger.warning(f"Failed to send verification email to {email}")
                # Don't fail registration if email fails - user can request resend
            
            # Log successful registration
            self.auth_logger.log_registration_attempt(
                email=email,
                tenant_id=tenant_id,
                success=True,
                ip_address=ip_address,
                user_agent=user_agent,
                user_id=user_id
            )
            
            logger.info(f"User registered successfully: {user_id} ({email}) in tenant {tenant_id}")
            
            return UserRegistrationResult(
                success=True,
                user_id=user_id,
                message="Registration successful. Please check your email for verification code.",
                requires_verification=True
            )
            
        except Exception as e:
            error_msg = "Registration failed due to a system error. Please try again."
            self.auth_logger.log_registration_attempt(
                email=email,
                tenant_id=tenant_id,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                error_message=str(e)
            )
            logger.error(f"User registration failed for {email}: {e}", exc_info=True)
            return UserRegistrationResult(
                success=False,
                message=error_msg,
                requires_verification=False
            )
    
    async def verify_email(self, 
                         user_id: str, 
                         verification_code: str,
                         ip_address: Optional[str] = None,
                         user_agent: Optional[str] = None) -> EmailVerificationResult:
        """
        Verify user's email with the provided verification code.
        
        Args:
            user_id: User ID
            verification_code: Verification code from email
            ip_address: Client IP address
            user_agent: Client user agent string
            
        Returns:
            EmailVerificationResult with verification outcome
        """
        try:
            now = datetime.utcnow()
            
            async with get_db_context() as db:
                # Check if verification code exists and is valid
                cursor = await db.execute("""
                    SELECT expires_at FROM email_verifications 
                    WHERE user_id = ? AND verification_code = ?
                """, (user_id, verification_code))
                
                result = await cursor.fetchone()
                if not result:
                    error_msg = "Invalid verification code"
                    self.auth_logger.log_verification_attempt(
                        user_id=user_id,
                        success=False,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        error_message=error_msg
                    )
                    return EmailVerificationResult(
                        success=False,
                        message=error_msg
                    )
                
                expires_at_str = result[0]
                # Parse expiration time
                if expires_at_str.endswith('Z'):
                    expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00')).replace(tzinfo=None)
                else:
                    expires_at = datetime.fromisoformat(expires_at_str)
                
                # Check if code has expired
                if now > expires_at:
                    # Clean up expired code
                    await db.execute("""
                        DELETE FROM email_verifications WHERE user_id = ?
                    """, (user_id,))
                    await db.commit()
                    
                    error_msg = "Verification code has expired. Please request a new one."
                    self.auth_logger.log_verification_attempt(
                        user_id=user_id,
                        success=False,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        error_message=error_msg,
                        code_expired=True
                    )
                    return EmailVerificationResult(
                        success=False,
                        message=error_msg
                    )
                
                # Mark user as verified
                await db.execute("""
                    UPDATE users SET is_verified = ?, updated_at = ?
                    WHERE id = ?
                """, (True, now, user_id))
                
                # Clean up verification code
                await db.execute("""
                    DELETE FROM email_verifications WHERE user_id = ?
                """, (user_id,))
                
                await db.commit()
                
                # Log successful verification
                self.auth_logger.log_verification_attempt(
                    user_id=user_id,
                    success=True,
                    ip_address=ip_address,
                    user_agent=user_agent
                )
                
                logger.info(f"Email verified successfully for user {user_id}")
                
                return EmailVerificationResult(
                    success=True,
                    message="Email verified successfully. You can now log in."
                )
                
        except Exception as e:
            error_msg = "Verification failed due to a system error. Please try again."
            self.auth_logger.log_verification_attempt(
                user_id=user_id,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                error_message=str(e)
            )
            logger.error(f"Email verification failed for user {user_id}: {e}", exc_info=True)
            return EmailVerificationResult(
                success=False,
                message=error_msg
            )
    
    async def authenticate_user(self, 
                              email: str, 
                              password: str, 
                              tenant_id: str = "default",
                              ip: Optional[str] = None,
                              user_agent: Optional[str] = None) -> LoginResult:
        """
        Authenticate user with email and password.
        
        Args:
            email: User's email address
            password: Plain text password
            tenant_id: Tenant ID (defaults to "default")
            ip: Client IP address
            user_agent: Client user agent string
            
        Returns:
            LoginResult with authentication outcome
        """
        try:
            # Normalize email
            email = email.lower().strip()
            
            async with get_db_context() as db:
                # Get user record
                cursor = await db.execute("""
                    SELECT id, password_hash, is_verified 
                    FROM users 
                    WHERE email = ? AND tenant_id = ?
                """, (email, tenant_id))
                
                result = await cursor.fetchone()
                if not result:
                    error_msg = "Invalid email or password"
                    self.auth_logger.log_login_attempt(
                        email=email,
                        tenant_id=tenant_id,
                        success=False,
                        ip_address=ip,
                        user_agent=user_agent,
                        error_message=error_msg
                    )
                    return LoginResult(
                        success=False,
                        message=error_msg
                    )
                
                user_id, password_hash, is_verified = result
                
                # Verify password
                if not self.password_service.verify_password(password, password_hash):
                    error_msg = "Invalid email or password"
                    self.auth_logger.log_login_attempt(
                        email=email,
                        tenant_id=tenant_id,
                        success=False,
                        ip_address=ip,
                        user_agent=user_agent,
                        user_id=user_id,
                        error_message=error_msg
                    )
                    return LoginResult(
                        success=False,
                        message=error_msg
                    )
                
                # Check if email is verified
                if not is_verified:
                    error_msg = "Please verify your email address before logging in"
                    self.auth_logger.log_login_attempt(
                        email=email,
                        tenant_id=tenant_id,
                        success=False,
                        ip_address=ip,
                        user_agent=user_agent,
                        user_id=user_id,
                        error_message=error_msg
                    )
                    return LoginResult(
                        success=False,
                        message=error_msg
                    )
                
                # Create session with enhanced user context
                session_id = await self.session_manager.create_session(
                    user_id=user_id,
                    tenant_id=tenant_id,
                    ip=ip,
                    user_agent=user_agent
                )
                
                # Log session creation
                self.auth_logger.log_session_created(
                    user_id=user_id,
                    tenant_id=tenant_id,
                    session_id=session_id,
                    ip_address=ip,
                    user_agent=user_agent
                )
                
                # Log successful login
                self.auth_logger.log_login_attempt(
                    email=email,
                    tenant_id=tenant_id,
                    success=True,
                    ip_address=ip,
                    user_agent=user_agent,
                    user_id=user_id,
                    session_id=session_id
                )
                
                auth_context = AuthContext(
                    user_id=user_id,
                    tenant_id=tenant_id,
                    session_id=session_id
                )
                
                logger.info(f"User authenticated successfully: {user_id} ({email}) in tenant {tenant_id}")
                
                return LoginResult(
                    success=True,
                    auth_context=auth_context,
                    message="Login successful",
                    session_id=session_id
                )
                
        except Exception as e:
            error_msg = "Login failed due to a system error. Please try again."
            self.auth_logger.log_login_attempt(
                email=email,
                tenant_id=tenant_id,
                success=False,
                ip_address=ip,
                user_agent=user_agent,
                error_message=str(e)
            )
            logger.error(f"Authentication failed for {email}: {e}", exc_info=True)
            return LoginResult(
                success=False,
                message=error_msg
            )
    
    async def resend_verification_code(self, 
                                     email: str, 
                                     tenant_id: str = "default",
                                     ip_address: Optional[str] = None,
                                     user_agent: Optional[str] = None) -> bool:
        """
        Resend verification code to user's email.
        
        Args:
            email: User's email address
            tenant_id: Tenant ID
            ip_address: Client IP address
            user_agent: Client user agent string
            
        Returns:
            True if code was resent successfully, False otherwise
        """
        try:
            # Normalize email
            email = email.lower().strip()
            
            async with get_db_context() as db:
                # Get user record
                cursor = await db.execute("""
                    SELECT id, is_verified FROM users 
                    WHERE email = ? AND tenant_id = ?
                """, (email, tenant_id))
                
                result = await cursor.fetchone()
                if not result:
                    logger.warning(f"Resend verification requested for non-existent email: {email}")
                    self.auth_logger.log_verification_code_resent(
                        email=email,
                        user_id="unknown",
                        tenant_id=tenant_id,
                        success=False,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        error_message="User not found"
                    )
                    return False
                
                user_id, is_verified = result
                
                # Don't resend if already verified
                if is_verified:
                    logger.info(f"Resend verification requested for already verified user: {user_id}")
                    self.auth_logger.log_verification_code_resent(
                        email=email,
                        user_id=user_id,
                        tenant_id=tenant_id,
                        success=True,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        error_message="User already verified"
                    )
                    return True  # Return True to avoid revealing account status
                
                # Generate and store new verification code
                verification_code = self._generate_verification_code()
                await self._store_verification_code(user_id, verification_code)
                
                # Send verification email
                email_sent = await self.email_service.send_verification_email(email, verification_code)
                
                # Log the resend attempt
                self.auth_logger.log_verification_code_resent(
                    email=email,
                    user_id=user_id,
                    tenant_id=tenant_id,
                    success=email_sent,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    error_message=None if email_sent else "Failed to send email"
                )
                
                if email_sent:
                    logger.info(f"Verification code resent to {email}")
                else:
                    logger.error(f"Failed to resend verification code to {email}")
                
                return email_sent
                
        except Exception as e:
            self.auth_logger.log_verification_code_resent(
                email=email,
                user_id="unknown",
                tenant_id=tenant_id,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                error_message=str(e)
            )
            logger.error(f"Failed to resend verification code to {email}: {e}", exc_info=True)
            return False
    
    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        """
        Get user information by user ID.
        
        Args:
            user_id: User ID
            
        Returns:
            User object if found, None otherwise
        """
        try:
            async with get_db_context() as db:
                cursor = await db.execute("""
                    SELECT id, email, tenant_id, created_at 
                    FROM users 
                    WHERE id = ?
                """, (user_id,))
                
                result = await cursor.fetchone()
                if not result:
                    return None
                
                user_id, email, tenant_id, created_at = result
                
                # Parse created_at timestamp
                if created_at.endswith('Z'):
                    created_dt = datetime.fromisoformat(created_at.replace('Z', '+00:00')).replace(tzinfo=None)
                else:
                    created_dt = datetime.fromisoformat(created_at)
                
                return User(
                    id=user_id,
                    email=email,
                    tenant_id=tenant_id,
                    created_at=created_dt
                )
                
        except Exception as e:
            logger.error(f"Failed to get user {user_id}: {e}", exc_info=True)
            return None
    
    async def validate_password_strength(self, password: str) -> PasswordValidationResult:
        """
        Validate password strength.
        
        Args:
            password: Password to validate
            
        Returns:
            PasswordValidationResult with validation details
        """
        return self.password_service.validate_strength(password)

def create_auth_service(email_config: EmailConfig) -> AuthService:
    """
    Factory function to create AuthService with all dependencies.
    
    Args:
        email_config: Email configuration for sending verification emails
        
    Returns:
        Configured AuthService instance
    """
    from services.auth_logger import auth_logger
    from services.session_manager import session_manager
    
    password_service = PasswordService()
    email_service = EmailService(email_config)
    
    return AuthService(
        password_service=password_service,
        email_service=email_service,
        session_manager=session_manager,
        auth_logger=auth_logger
    )