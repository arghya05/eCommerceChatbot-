"""
Authentication logging service for tracking auth events and security monitoring.
"""
import logging
import json
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path
from logging.handlers import RotatingFileHandler
from enum import Enum


class AuthEventType(Enum):
    """Types of authentication events to log."""
    REGISTRATION_ATTEMPT = "registration_attempt"
    REGISTRATION_SUCCESS = "registration_success"
    REGISTRATION_FAILURE = "registration_failure"
    LOGIN_ATTEMPT = "login_attempt"
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT_ATTEMPT = "logout_attempt"
    LOGOUT_SUCCESS = "logout_success"
    LOGOUT_FAILURE = "logout_failure"
    EMAIL_VERIFICATION_ATTEMPT = "email_verification_attempt"
    EMAIL_VERIFICATION_SUCCESS = "email_verification_success"
    EMAIL_VERIFICATION_FAILURE = "email_verification_failure"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    PASSWORD_RESET_SUCCESS = "password_reset_success"
    PASSWORD_RESET_FAILURE = "password_reset_failure"
    SESSION_CREATED = "session_created"
    SESSION_INVALIDATED = "session_invalidated"
    VERIFICATION_CODE_RESENT = "verification_code_resent"


class AuthLogger:
    """
    Specialized logger for authentication events with structured logging
    and security monitoring capabilities.
    """
    
    def __init__(self, 
                 log_file_path: str = "logs/auth.log",
                 max_file_size: int = 10 * 1024 * 1024,  # 10MB
                 backup_count: int = 5,
                 log_level: int = logging.INFO):
        """
        Initialize authentication logger.
        
        Args:
            log_file_path: Path to the auth log file
            max_file_size: Maximum size of log file before rotation (bytes)
            backup_count: Number of backup files to keep
            log_level: Logging level
        """
        self.log_file_path = Path(log_file_path)
        self.max_file_size = max_file_size
        self.backup_count = backup_count
        
        # Ensure log directory exists
        self.log_file_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Create dedicated logger for auth events
        self.logger = logging.getLogger("auth_events")
        self.logger.setLevel(log_level)
        
        # Remove any existing handlers to avoid duplicates
        self.logger.handlers.clear()
        
        # Create rotating file handler
        file_handler = RotatingFileHandler(
            filename=self.log_file_path,
            maxBytes=self.max_file_size,
            backupCount=self.backup_count,
            encoding='utf-8'
        )
        
        # Create formatter for structured logging
        formatter = logging.Formatter(
            fmt='%(asctime)s | %(levelname)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S UTC'
        )
        file_handler.setFormatter(formatter)
        
        # Add handler to logger
        self.logger.addHandler(file_handler)
        
        # Prevent propagation to root logger to avoid duplicate logs
        self.logger.propagate = False
    
    def _create_log_entry(self, 
                         event_type: AuthEventType,
                         success: bool,
                         email: Optional[str] = None,
                         user_id: Optional[str] = None,
                         tenant_id: Optional[str] = None,
                         ip_address: Optional[str] = None,
                         user_agent: Optional[str] = None,
                         error_message: Optional[str] = None,
                         additional_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Create a structured log entry for authentication events.
        
        Args:
            event_type: Type of authentication event
            success: Whether the event was successful
            email: User's email address (masked for privacy)
            user_id: User ID
            tenant_id: Tenant ID
            ip_address: Client IP address
            user_agent: Client user agent string
            error_message: Error message if event failed
            additional_data: Additional event-specific data
            
        Returns:
            Structured log entry as dictionary
        """
        # Mask email for privacy (show first 2 chars and domain)
        masked_email = None
        if email:
            if '@' in email:
                local, domain = email.split('@', 1)
                if len(local) > 2:
                    masked_email = f"{local[:2]}***@{domain}"
                else:
                    masked_email = f"***@{domain}"
            else:
                masked_email = "***"
        
        # Truncate user agent for readability
        truncated_user_agent = None
        if user_agent:
            truncated_user_agent = user_agent[:100] + "..." if len(user_agent) > 100 else user_agent
        
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "event_type": event_type.value,
            "success": success,
            "email": masked_email,
            "user_id": user_id,
            "tenant_id": tenant_id or "default",
            "ip_address": ip_address,
            "user_agent": truncated_user_agent,
            "error_message": error_message
        }
        
        # Add additional data if provided
        if additional_data:
            log_entry.update(additional_data)
        
        # Remove None values for cleaner logs
        return {k: v for k, v in log_entry.items() if v is not None}
    
    def _log_event(self, 
                  level: int,
                  event_type: AuthEventType,
                  success: bool,
                  **kwargs) -> None:
        """
        Log an authentication event with structured data.
        
        Args:
            level: Logging level
            event_type: Type of authentication event
            success: Whether the event was successful
            **kwargs: Additional event data
        """
        log_entry = self._create_log_entry(event_type, success, **kwargs)
        log_message = json.dumps(log_entry, separators=(',', ':'))
        self.logger.log(level, log_message)
    
    def log_registration_attempt(self, 
                               email: str,
                               tenant_id: str,
                               success: bool,
                               ip_address: Optional[str] = None,
                               user_agent: Optional[str] = None,
                               user_id: Optional[str] = None,
                               error_message: Optional[str] = None) -> None:
        """
        Log user registration attempt.
        
        Args:
            email: User's email address
            tenant_id: Tenant ID
            success: Whether registration was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            user_id: Generated user ID (if successful)
            error_message: Error message (if failed)
        """
        event_type = AuthEventType.REGISTRATION_SUCCESS if success else AuthEventType.REGISTRATION_FAILURE
        level = logging.INFO if success else logging.WARNING
        
        self._log_event(
            level=level,
            event_type=event_type,
            success=success,
            email=email,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            user_id=user_id,
            error_message=error_message
        )
    
    def log_login_attempt(self,
                         email: str,
                         tenant_id: str,
                         success: bool,
                         ip_address: Optional[str] = None,
                         user_agent: Optional[str] = None,
                         user_id: Optional[str] = None,
                         session_id: Optional[str] = None,
                         error_message: Optional[str] = None) -> None:
        """
        Log user login attempt.
        
        Args:
            email: User's email address
            tenant_id: Tenant ID
            success: Whether login was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            user_id: User ID (if successful)
            session_id: Session ID (if successful)
            error_message: Error message (if failed)
        """
        event_type = AuthEventType.LOGIN_SUCCESS if success else AuthEventType.LOGIN_FAILURE
        level = logging.INFO if success else logging.WARNING
        
        additional_data = {}
        if session_id:
            # Only log first 8 characters of session ID for security
            additional_data["session_id_prefix"] = session_id[:8]
        
        self._log_event(
            level=level,
            event_type=event_type,
            success=success,
            email=email,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            user_id=user_id,
            error_message=error_message,
            additional_data=additional_data
        )
    
    def log_verification_attempt(self,
                               user_id: str,
                               success: bool,
                               ip_address: Optional[str] = None,
                               user_agent: Optional[str] = None,
                               error_message: Optional[str] = None,
                               code_expired: bool = False) -> None:
        """
        Log email verification attempt.
        
        Args:
            user_id: User ID
            success: Whether verification was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            error_message: Error message (if failed)
            code_expired: Whether the verification code was expired
        """
        event_type = AuthEventType.EMAIL_VERIFICATION_SUCCESS if success else AuthEventType.EMAIL_VERIFICATION_FAILURE
        level = logging.INFO if success else logging.WARNING
        
        additional_data = {}
        if code_expired:
            additional_data["code_expired"] = True
        
        self._log_event(
            level=level,
            event_type=event_type,
            success=success,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            error_message=error_message,
            additional_data=additional_data
        )
    
    def log_verification_code_resent(self,
                                   email: str,
                                   user_id: str,
                                   tenant_id: str,
                                   success: bool,
                                   ip_address: Optional[str] = None,
                                   user_agent: Optional[str] = None,
                                   error_message: Optional[str] = None) -> None:
        """
        Log verification code resend attempt.
        
        Args:
            email: User's email address
            user_id: User ID
            tenant_id: Tenant ID
            success: Whether resend was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            error_message: Error message (if failed)
        """
        level = logging.INFO if success else logging.WARNING
        
        self._log_event(
            level=level,
            event_type=AuthEventType.VERIFICATION_CODE_RESENT,
            success=success,
            email=email,
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            error_message=error_message
        )
    
    def log_session_created(self,
                          user_id: str,
                          tenant_id: str,
                          session_id: str,
                          ip_address: Optional[str] = None,
                          user_agent: Optional[str] = None) -> None:
        """
        Log session creation.
        
        Args:
            user_id: User ID
            tenant_id: Tenant ID
            session_id: Session ID
            ip_address: Client IP address
            user_agent: Client user agent string
        """
        additional_data = {
            "session_id_prefix": session_id[:8]  # Only log prefix for security
        }
        
        self._log_event(
            level=logging.INFO,
            event_type=AuthEventType.SESSION_CREATED,
            success=True,
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            additional_data=additional_data
        )
    
    def log_logout_attempt(self,
                         user_id: str,
                         tenant_id: str,
                         session_id: str,
                         success: bool,
                         ip_address: Optional[str] = None,
                         user_agent: Optional[str] = None,
                         error_message: Optional[str] = None) -> None:
        """
        Log user logout attempt.
        
        Args:
            user_id: User ID
            tenant_id: Tenant ID
            session_id: Session ID
            success: Whether logout was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            error_message: Error message (if failed)
        """
        event_type = AuthEventType.LOGOUT_SUCCESS if success else AuthEventType.LOGOUT_FAILURE
        level = logging.INFO if success else logging.WARNING
        
        additional_data = {
            "session_id_prefix": session_id[:8]  # Only log prefix for security
        }
        
        self._log_event(
            level=level,
            event_type=event_type,
            success=success,
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            error_message=error_message,
            additional_data=additional_data
        )

    def log_session_invalidated(self,
                              user_id: Optional[str] = None,
                              tenant_id: Optional[str] = None,
                              session_id: Optional[str] = None,
                              reason: str = "logout",
                              ip_address: Optional[str] = None) -> None:
        """
        Log session invalidation.
        
        Args:
            user_id: User ID (if known)
            tenant_id: Tenant ID (if known)
            session_id: Session ID (if known)
            reason: Reason for invalidation
            ip_address: Client IP address
        """
        additional_data = {
            "reason": reason
        }
        
        if session_id:
            additional_data["session_id_prefix"] = session_id[:8]
        
        self._log_event(
            level=logging.INFO,
            event_type=AuthEventType.SESSION_INVALIDATED,
            success=True,
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            additional_data=additional_data
        )
    
    def log_password_reset_request(self,
                                 email: str,
                                 tenant_id: str,
                                 success: bool,
                                 ip_address: Optional[str] = None,
                                 user_agent: Optional[str] = None,
                                 error_message: Optional[str] = None) -> None:
        """
        Log password reset request.
        
        Args:
            email: User's email address
            tenant_id: Tenant ID
            success: Whether request was successful
            ip_address: Client IP address
            user_agent: Client user agent string
            error_message: Error message (if failed)
        """
        level = logging.INFO if success else logging.WARNING
        
        self._log_event(
            level=level,
            event_type=AuthEventType.PASSWORD_RESET_REQUEST,
            success=success,
            email=email,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            error_message=error_message
        )
    
    def log_security_event(self,
                         event_description: str,
                         severity: str = "medium",
                         user_id: Optional[str] = None,
                         email: Optional[str] = None,
                         tenant_id: Optional[str] = None,
                         ip_address: Optional[str] = None,
                         user_agent: Optional[str] = None,
                         additional_data: Optional[Dict[str, Any]] = None) -> None:
        """
        Log security-related events.
        
        Args:
            event_description: Description of the security event
            severity: Severity level (low, medium, high, critical)
            user_id: User ID (if applicable)
            email: User's email address (if applicable)
            tenant_id: Tenant ID (if applicable)
            ip_address: Client IP address
            user_agent: Client user agent string
            additional_data: Additional event data
        """
        # Determine log level based on severity
        level_map = {
            "low": logging.INFO,
            "medium": logging.WARNING,
            "high": logging.ERROR,
            "critical": logging.CRITICAL
        }
        level = level_map.get(severity.lower(), logging.WARNING)
        
        event_data = {
            "event_description": event_description,
            "severity": severity
        }
        
        if additional_data:
            event_data.update(additional_data)
        
        self._log_event(
            level=level,
            event_type=AuthEventType.LOGIN_FAILURE,  # Use generic event type for security events
            success=False,
            email=email,
            user_id=user_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
            additional_data=event_data
        )
    
    def get_log_file_path(self) -> Path:
        """Get the path to the auth log file."""
        return self.log_file_path
    
    def rotate_logs(self) -> None:
        """Manually trigger log rotation."""
        for handler in self.logger.handlers:
            if isinstance(handler, RotatingFileHandler):
                handler.doRollover()


# Global auth logger instance
auth_logger = AuthLogger()