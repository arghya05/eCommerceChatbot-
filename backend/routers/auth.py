"""
Authentication routes for login, logout, registration, and session management.
"""
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from fastapi import APIRouter, Request, Response, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field, validator, ValidationError

from services.session_manager import session_manager
from services.auth_service import AuthService, create_auth_service
from services.email_service import EmailConfig
from services.rate_limiter import check_rate_limit_for_request, rate_limiter
from middleware.auth_middleware import get_auth_context, AuthMiddleware
from models.auth import AuthContext, User
from database import get_db_context
from utils.errors import (
    ValidationError as ServiceValidationError,
    AuthenticationError,
    RateLimitError,
    ErrorResponse,
    ErrorCategory,
    ErrorSeverity
)
from config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])

# Initialize auth service with configuration
settings = get_settings()
email_config = settings.get_email_config()

# Create auth service if email configuration is available
auth_service = None
if email_config:
    auth_service = create_auth_service(email_config)
    logger.info("Authentication service initialized with email configuration")
else:
    logger.warning("Email configuration not found - authentication features will be limited")


class RegisterRequest(BaseModel):
    """User registration request model."""
    email: EmailStr = Field(..., description="User's email address")
    password: str = Field(..., min_length=8, description="User's password (minimum 8 characters)")
    confirm_password: str = Field(..., description="Password confirmation")
    tenant_id: Optional[str] = Field("default", description="Tenant ID (optional, defaults to 'default')")
    
    @validator('confirm_password')
    def passwords_match(cls, v, values, **kwargs):
        if 'password' in values and v != values['password']:
            raise ValueError('Passwords do not match')
        return v


class RegisterResponse(BaseModel):
    """User registration response model."""
    success: bool
    message: str
    user_id: Optional[str] = None
    requires_verification: bool = True


class LoginRequest(BaseModel):
    """Login request model."""
    email: EmailStr = Field(..., description="User's email address")
    password: str = Field(..., description="User's password")
    tenant_id: Optional[str] = Field("default", description="Tenant ID (optional, defaults to 'default')")


class LoginResponse(BaseModel):
    """Login response model."""
    success: bool
    message: str
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    session_id: Optional[str] = None
    csrf_token: Optional[str] = None


class VerifyEmailRequest(BaseModel):
    """Email verification request model."""
    user_id: str = Field(..., description="User ID from registration")
    verification_code: str = Field(..., min_length=6, max_length=6, description="6-digit verification code")


class VerifyEmailResponse(BaseModel):
    """Email verification response model."""
    success: bool
    message: str


class ResendVerificationRequest(BaseModel):
    """Resend verification code request model."""
    email: EmailStr = Field(..., description="User's email address")
    tenant_id: Optional[str] = Field("default", description="Tenant ID (optional, defaults to 'default')")


class ResendVerificationResponse(BaseModel):
    """Resend verification code response model."""
    success: bool
    message: str


class LogoutResponse(BaseModel):
    """Logout response model."""
    success: bool
    message: str


# This would be injected as a dependency in production
auth_middleware_instance: Optional[AuthMiddleware] = None


def initialize_auth_service() -> None:
    """Initialize the auth service with current configuration."""
    global auth_service
    settings = get_settings()
    email_config = settings.get_email_config()
    
    if email_config:
        auth_service = create_auth_service(email_config)
        logger.info("Authentication service initialized with email configuration")
    else:
        logger.warning("Email configuration not found - authentication features will be limited")


def _check_auth_service_available() -> None:
    """Check if auth service is available and raise error if not."""
    if auth_service is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not available. Please check server configuration."
        )


def set_auth_middleware(middleware: AuthMiddleware) -> None:
    """Set the auth middleware instance for use in routes."""
    global auth_middleware_instance
    auth_middleware_instance = middleware


def _get_client_ip(request: Request) -> str:
    """Get client IP address from request."""
    # Check for forwarded headers (when behind proxy)
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    # Fallback to direct connection
    if hasattr(request, "client") and request.client:
        return request.client.host
    
    return "unknown"




@router.post("/register", response_model=RegisterResponse)
async def register(
    register_request: RegisterRequest,
    request: Request
) -> RegisterResponse:
    """
    Register a new user account.
    
    Args:
        register_request: Registration data including email, password, and optional tenant_id
        request: FastAPI request object for IP tracking
        
    Returns:
        Registration response with success status and user_id if successful
        
    Raises:
        HTTPException: For validation errors, rate limiting, or server errors
    """
    try:
        # Check if auth service is available
        _check_auth_service_available()
        
        # Get client information for logging and rate limiting
        client_ip = _get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Check rate limits for registration attempts
        try:
            rate_limit_result = await check_rate_limit_for_request(
                user_id=f"anonymous_{client_ip}",
                ip_address=client_ip,
                endpoint_type="http_auth"
            )
            
            # Add rate limit headers to response
            response_headers = rate_limiter.get_rate_limit_headers(rate_limit_result)
            
        except RateLimitError as e:
            logger.warning(f"Rate limit exceeded for registration from {client_ip}")
            error_response = ErrorResponse(
                error_code=e.error_code,
                message=e.message,
                user_message=e.user_message,
                retry_after=e.retry_after,
                timestamp=datetime.utcnow().isoformat() + 'Z',
                category=ErrorCategory.RATE_LIMIT,
                severity=ErrorSeverity.MEDIUM,
                details=e.details
            )
            return JSONResponse(
                status_code=429,
                content=error_response.model_dump(),
                headers={"Retry-After": str(e.retry_after)}
            )
        
        # Validate request data
        if not register_request.email or not register_request.password:
            raise ServiceValidationError(
                "Email and password are required",
                error_code="MISSING_REQUIRED_FIELDS",
                user_message="Please provide both email and password",
                details={"missing_fields": ["email", "password"]}
            )
        
        # Register user through auth service
        result = await auth_service.register_user(
            email=register_request.email,
            password=register_request.password,
            tenant_id=register_request.tenant_id or "default",
            ip_address=client_ip,
            user_agent=user_agent
        )
        
        # Handle registration failure
        if not result.success:
            if "already exists" in result.message.lower():
                raise HTTPException(
                    status_code=409,
                    detail={
                        "error_code": "EMAIL_ALREADY_EXISTS",
                        "message": result.message,
                        "user_message": "An account with this email address already exists. Please use a different email or try logging in.",
                        "category": "validation"
                    }
                )
            elif "password" in result.message.lower():
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error_code": "INVALID_PASSWORD",
                        "message": result.message,
                        "user_message": result.message,
                        "category": "validation"
                    }
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error_code": "REGISTRATION_FAILED",
                        "message": result.message,
                        "user_message": result.message,
                        "category": "validation"
                    }
                )
        
        logger.info(f"User registration successful: {result.user_id} from {client_ip}")
        
        return RegisterResponse(
            success=result.success,
            message=result.message,
            user_id=result.user_id,
            requires_verification=result.requires_verification
        )
        
    except HTTPException:
        raise
    except ValidationError as e:
        logger.warning(f"Registration validation error: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "VALIDATION_ERROR",
                "message": "Invalid input data",
                "user_message": "Please check your input and try again",
                "category": "validation",
                "details": e.errors()
            }
        )
    except Exception as e:
        logger.error(f"Registration error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "Registration failed due to a system error",
                "user_message": "Something went wrong. Please try again later.",
                "category": "internal"
            }
        )


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(
    verify_request: VerifyEmailRequest,
    request: Request
) -> VerifyEmailResponse:
    """
    Verify user's email address with verification code.
    
    Args:
        verify_request: Verification data including user_id and verification_code
        request: FastAPI request object for IP tracking
        
    Returns:
        Verification response with success status
        
    Raises:
        HTTPException: For validation errors, rate limiting, or server errors
    """
    try:
        # Get client information for logging and rate limiting
        client_ip = _get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Check rate limits for verification attempts
        try:
            rate_limit_result = await check_rate_limit_for_request(
                user_id=f"verify_{verify_request.user_id}",
                ip_address=client_ip,
                endpoint_type="http_auth"
            )
            
        except RateLimitError as e:
            logger.warning(f"Rate limit exceeded for verification attempt from {client_ip}")
            error_response = ErrorResponse(
                error_code=e.error_code,
                message=e.message,
                user_message="Too many verification attempts. Please wait before trying again.",
                retry_after=e.retry_after,
                timestamp=datetime.utcnow().isoformat() + 'Z',
                category=ErrorCategory.RATE_LIMIT,
                severity=ErrorSeverity.MEDIUM,
                details={"user_id": verify_request.user_id, "ip": client_ip[:8] + "..."}
            )
            return JSONResponse(
                status_code=429,
                content=error_response.model_dump(),
                headers={"Retry-After": str(e.retry_after)}
            )
        
        # Validate request data
        if not verify_request.user_id or not verify_request.verification_code:
            raise ServiceValidationError(
                "User ID and verification code are required",
                error_code="MISSING_VERIFICATION_DATA",
                user_message="Please provide both user ID and verification code"
            )
        
        # Validate verification code format
        if len(verify_request.verification_code) != 6 or not verify_request.verification_code.isdigit():
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "INVALID_VERIFICATION_CODE_FORMAT",
                    "message": "Verification code must be 6 digits",
                    "user_message": "Please enter a valid 6-digit verification code",
                    "category": "validation"
                }
            )
        
        # Verify email through auth service
        result = await auth_service.verify_email(
            user_id=verify_request.user_id,
            verification_code=verify_request.verification_code,
            ip_address=client_ip,
            user_agent=user_agent
        )
        
        if not result.success:
            if "invalid" in result.message.lower():
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error_code": "INVALID_VERIFICATION_CODE",
                        "message": result.message,
                        "user_message": "The verification code you entered is incorrect. Please check and try again.",
                        "category": "validation"
                    }
                )
            elif "expired" in result.message.lower():
                raise HTTPException(
                    status_code=410,
                    detail={
                        "error_code": "VERIFICATION_CODE_EXPIRED",
                        "message": result.message,
                        "user_message": "Your verification code has expired. Please request a new one.",
                        "category": "validation"
                    }
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error_code": "VERIFICATION_FAILED",
                        "message": result.message,
                        "user_message": result.message,
                        "category": "validation"
                    }
                )
        
        logger.info(f"Email verification successful for user {verify_request.user_id} from {client_ip}")
        
        return VerifyEmailResponse(
            success=result.success,
            message=result.message
        )
        
    except HTTPException:
        raise
    except ValidationError as e:
        logger.warning(f"Email verification validation error: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "VALIDATION_ERROR",
                "message": "Invalid input data",
                "user_message": "Please check your input and try again",
                "category": "validation",
                "details": e.errors()
            }
        )
    except Exception as e:
        logger.error(f"Email verification error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "Email verification failed due to a system error",
                "user_message": "Something went wrong. Please try again later.",
                "category": "internal"
            }
        )


@router.post("/resend-verification", response_model=ResendVerificationResponse)
async def resend_verification(
    resend_request: ResendVerificationRequest,
    request: Request
) -> ResendVerificationResponse:
    """
    Resend verification code to user's email.
    
    Args:
        resend_request: Resend request data including email and optional tenant_id
        request: FastAPI request object for IP tracking
        
    Returns:
        Resend response with success status
        
    Raises:
        HTTPException: For validation errors, rate limiting, or server errors
    """
    try:
        # Get client information for logging and rate limiting
        client_ip = _get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Check rate limits for resend attempts (more restrictive)
        try:
            # Use a more restrictive rate limit for resend operations
            from services.rate_limiter import RateLimitConfig
            resend_config = RateLimitConfig(
                requests_per_minute=3,  # Only 3 resends per minute
                requests_per_hour=10,   # 10 per hour
                burst_size=1,           # No burst allowed
                window_size=60
            )
            
            rate_limit_result = await rate_limiter.check_rate_limit(
                identifier=f"resend_{resend_request.email}",
                limit_type="per_user",
                config_name="resend_verification",
                custom_config=resend_config
            )
            
        except RateLimitError as e:
            logger.warning(f"Rate limit exceeded for resend verification from {client_ip} for {resend_request.email}")
            error_response = ErrorResponse(
                error_code=e.error_code,
                message=e.message,
                user_message="Too many resend requests. Please wait before requesting another verification code.",
                retry_after=e.retry_after,
                timestamp=datetime.utcnow().isoformat() + 'Z',
                category=ErrorCategory.RATE_LIMIT,
                severity=ErrorSeverity.MEDIUM,
                details={"email": resend_request.email, "ip": client_ip[:8] + "..."}
            )
            return JSONResponse(
                status_code=429,
                content=error_response.model_dump(),
                headers={"Retry-After": str(e.retry_after)}
            )
        
        # Validate request data
        if not resend_request.email:
            raise ServiceValidationError(
                "Email is required",
                error_code="MISSING_EMAIL",
                user_message="Please provide your email address"
            )
        
        # Resend verification code through auth service
        success = await auth_service.resend_verification_code(
            email=resend_request.email,
            tenant_id=resend_request.tenant_id or "default",
            ip_address=client_ip,
            user_agent=user_agent
        )
        
        # Always return success to avoid revealing account existence
        # The auth service handles the actual logic internally
        message = "If an account with this email exists and is not yet verified, a new verification code has been sent."
        
        logger.info(f"Resend verification request processed for {resend_request.email} from {client_ip}")
        
        return ResendVerificationResponse(
            success=True,  # Always return True for security
            message=message
        )
        
    except HTTPException:
        raise
    except ValidationError as e:
        logger.warning(f"Resend verification validation error: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "VALIDATION_ERROR",
                "message": "Invalid input data",
                "user_message": "Please check your input and try again",
                "category": "validation",
                "details": e.errors()
            }
        )
    except Exception as e:
        logger.error(f"Resend verification error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "Failed to process resend request due to a system error",
                "user_message": "Something went wrong. Please try again later.",
                "category": "internal"
            }
        )


@router.post("/login", response_model=LoginResponse)
async def login(
    login_request: LoginRequest,
    request: Request,
    response: Response
) -> LoginResponse:
    """
    Authenticate user and create session.
    
    Args:
        login_request: Login credentials
        request: FastAPI request object
        response: FastAPI response object
        
    Returns:
        Login response with session cookie
        
    Raises:
        HTTPException: For authentication errors, rate limiting, or server errors
    """
    try:
        # Get client information
        client_ip = _get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Check rate limits for login attempts
        try:
            rate_limit_result = await check_rate_limit_for_request(
                user_id=f"login_{login_request.email}",
                ip_address=client_ip,
                endpoint_type="http_auth"
            )
            
        except RateLimitError as e:
            logger.warning(f"Rate limit exceeded for login attempt from {client_ip} for {login_request.email}")
            error_response = ErrorResponse(
                error_code=e.error_code,
                message=e.message,
                user_message="Too many login attempts. Please wait before trying again.",
                retry_after=e.retry_after,
                timestamp=datetime.utcnow().isoformat() + 'Z',
                category=ErrorCategory.RATE_LIMIT,
                severity=ErrorSeverity.MEDIUM,
                details={"email": login_request.email, "ip": client_ip[:8] + "..."}
            )
            return JSONResponse(
                status_code=429,
                content=error_response.model_dump(),
                headers={"Retry-After": str(e.retry_after)}
            )
        
        # Validate request data
        if not login_request.email or not login_request.password:
            raise ServiceValidationError(
                "Email and password are required",
                error_code="MISSING_CREDENTIALS",
                user_message="Please provide both email and password"
            )
        
        # Authenticate user through auth service
        result = await auth_service.authenticate_user(
            email=login_request.email,
            password=login_request.password,
            tenant_id=login_request.tenant_id or "default",
            ip=client_ip,
            user_agent=user_agent
        )
        
        if not result.success:
            # Return appropriate HTTP status based on error message
            if "verify your email" in result.message.lower():
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error_code": "EMAIL_NOT_VERIFIED",
                        "message": result.message,
                        "user_message": "Please verify your email address before logging in. Check your inbox for a verification code.",
                        "category": "authentication"
                    }
                )
            elif "invalid" in result.message.lower():
                raise HTTPException(
                    status_code=401,
                    detail={
                        "error_code": "INVALID_CREDENTIALS",
                        "message": "Invalid email or password",
                        "user_message": "The email or password you entered is incorrect. Please try again.",
                        "category": "authentication"
                    }
                )
            else:
                raise HTTPException(
                    status_code=401,
                    detail={
                        "error_code": "AUTHENTICATION_FAILED",
                        "message": result.message,
                        "user_message": "Login failed. Please check your credentials and try again.",
                        "category": "authentication"
                    }
                )
        
        # Set session cookie using middleware
        csrf_token = None
        if auth_middleware_instance and result.session_id:
            auth_middleware_instance.create_login_response(response, result.session_id)
            
            # Generate CSRF token
            csrf_token = auth_middleware_instance.get_csrf_token(result.auth_context)
        
        logger.info(f"User login successful: {result.auth_context.user_id} from {client_ip}")
        
        return LoginResponse(
            success=True,
            message=result.message,
            user_id=result.auth_context.user_id if result.auth_context else None,
            tenant_id=result.auth_context.tenant_id if result.auth_context else None,
            session_id=result.session_id,
            csrf_token=csrf_token
        )
        
    except HTTPException:
        raise
    except ValidationError as e:
        logger.warning(f"Login validation error: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "VALIDATION_ERROR",
                "message": "Invalid input data",
                "user_message": "Please check your input and try again",
                "category": "validation",
                "details": e.errors()
            }
        )
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "Login failed due to a system error",
                "user_message": "Something went wrong. Please try again later.",
                "category": "internal"
            }
        )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    auth_context: Optional[AuthContext] = Depends(get_auth_context)
) -> LogoutResponse:
    """
    Logout user and invalidate session.
    
    Args:
        request: FastAPI request object
        response: FastAPI response object
        auth_context: Current authentication context
        
    Returns:
        Logout response
    """
    try:
        client_ip = _get_client_ip(request)
        
        if auth_context:
            # Invalidate session
            await session_manager.invalidate_session(auth_context.session_id)
            
            # Log logout event
            from services.auth_logger import auth_logger
            auth_logger.log_logout_attempt(
                user_id=auth_context.user_id,
                tenant_id=auth_context.tenant_id,
                session_id=auth_context.session_id,
                ip_address=client_ip,
                user_agent=request.headers.get("User-Agent"),
                success=True
            )
            
            logger.info(f"User {auth_context.user_id} logged out from {client_ip}")
        
        # Clear session cookie using middleware
        if auth_middleware_instance:
            auth_middleware_instance.create_logout_response(response)
        
        return LogoutResponse(
            success=True,
            message="Logout successful"
        )
        
    except Exception as e:
        logger.error(f"Logout error: {e}", exc_info=True)
        
        # Log failed logout attempt
        if auth_context:
            from services.auth_logger import auth_logger
            auth_logger.log_logout_attempt(
                user_id=auth_context.user_id,
                tenant_id=auth_context.tenant_id,
                session_id=auth_context.session_id,
                ip_address=client_ip,
                user_agent=request.headers.get("User-Agent"),
                success=False,
                error_message=str(e)
            )
        
        # Still clear the cookie even if there's an error
        if auth_middleware_instance:
            auth_middleware_instance.create_logout_response(response)
        
        return LogoutResponse(
            success=True,
            message="Logout completed"
        )


@router.get("/me")
async def get_current_user(
    auth_context: AuthContext = Depends(get_auth_context)
) -> dict:
    """
    Get current user information.
    
    Args:
        auth_context: Current authentication context
        
    Returns:
        User information
    """
    try:
        # Get user details from database
        async with get_db_context() as db:
            cursor = await db.execute("""
                SELECT id, email, tenant_id, is_verified, created_at
                FROM users
                WHERE id = ? AND tenant_id = ?
            """, (auth_context.user_id, auth_context.tenant_id))
            
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found")
            
            user_id, email, tenant_id, is_verified, created_at = row
            
            return {
                "user_id": user_id,
                "email": email,
                "tenant_id": tenant_id,
                "is_verified": bool(is_verified),
                "created_at": created_at,
                "session_id": auth_context.session_id[:8] + "..."  # Partial session ID for debugging
            }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/csrf-token")
async def get_csrf_token(
    auth_context: AuthContext = Depends(get_auth_context)
) -> dict:
    """
    Get CSRF token for authenticated user.
    
    Ensures the token format matches what the authentication middleware
    validates, so frontend can use it for protected operations like logout.
    """
    # Prefer token format validated by AuthMiddleware
    if auth_middleware_instance:
        csrf_token = auth_middleware_instance.get_csrf_token(auth_context)
    else:
        # Fallback: generate via security middleware utility (unlikely in app runtime)
        from middleware.security_middleware import generate_csrf_token_for_user
        csrf_token = generate_csrf_token_for_user(auth_context)
    
    return {"csrf_token": csrf_token}


@router.get("/session-info")
async def get_session_info(
    auth_context: AuthContext = Depends(get_auth_context)
) -> dict:
    """
    Get session information for debugging/monitoring.
    
    Args:
        auth_context: Current authentication context
        
    Returns:
        Session information
    """
    try:
        session_info = await session_manager.get_session_info(auth_context.session_id)
        
        if not session_info:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Remove sensitive information
        safe_info = {
            "user_id": session_info["user_id"],
            "tenant_id": session_info["tenant_id"],
            "created_at": session_info["created_at"],
            "last_seen": session_info["last_seen"],
            "expires_at": session_info["expires_at"],
            "is_expired": session_info["is_expired"],
            "ip": session_info["ip"][:8] + "..." if session_info["ip"] else None,  # Partial IP
            "user_agent": session_info["user_agent"][:50] + "..." if session_info["user_agent"] and len(session_info["user_agent"]) > 50 else session_info["user_agent"]
        }
        
        return safe_info
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting session info: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/rate-limit-status")
async def get_rate_limit_status(
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context)
) -> dict:
    """
    Get current rate limit status for the authenticated user.
    
    Args:
        request: FastAPI request object
        auth_context: Current authentication context
        
    Returns:
        Rate limit status information
    """
    try:
        from middleware.rate_limit_middleware import get_rate_limit_status
        
        client_ip = _get_client_ip(request)
        
        status = await get_rate_limit_status(
            user_id=auth_context.user_id,
            ip_address=client_ip
        )
        
        return status
        
    except Exception as e:
        logger.error(f"Error getting rate limit status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


