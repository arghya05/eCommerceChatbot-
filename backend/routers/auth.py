"""
Authentication routes for login, logout, and session management.
"""
import logging
from typing import Optional
from datetime import datetime

from fastapi import APIRouter, Request, Response, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from services.session_manager import session_manager
from middleware.auth_middleware import get_auth_context, AuthMiddleware
from models.auth import AuthContext, User
from database import get_db_context

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    """Login request model."""
    email: str
    password: str  # In production, this would be hashed
    tenant_id: str


class LoginResponse(BaseModel):
    """Login response model."""
    success: bool
    message: str
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    csrf_token: Optional[str] = None


class LogoutResponse(BaseModel):
    """Logout response model."""
    success: bool
    message: str


# This would be injected as a dependency in production
auth_middleware_instance: Optional[AuthMiddleware] = None


def set_auth_middleware(middleware: AuthMiddleware) -> None:
    """Set the auth middleware instance for use in routes."""
    global auth_middleware_instance
    auth_middleware_instance = middleware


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
    """
    try:
        # In production, validate credentials against database with proper password hashing
        # For now, we'll do a simple validation
        user_id = await _validate_credentials(login_request.email, login_request.password, login_request.tenant_id)
        
        if not user_id:
            logger.warning(f"Failed login attempt for {login_request.email}")
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # Get client information
        client_ip = _get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Create session
        session_id = await session_manager.create_session(
            user_id=user_id,
            tenant_id=login_request.tenant_id,
            ip=client_ip,
            user_agent=user_agent
        )
        
        # Set session cookie using middleware
        if auth_middleware_instance:
            auth_middleware_instance.create_login_response(response, session_id)
            
            # Generate CSRF token
            auth_context = AuthContext(
                user_id=user_id,
                tenant_id=login_request.tenant_id,
                session_id=session_id
            )
            csrf_token = auth_middleware_instance.get_csrf_token(auth_context)
        else:
            csrf_token = None
        
        logger.info(f"User {user_id} logged in successfully from {client_ip}")
        
        return LoginResponse(
            success=True,
            message="Login successful",
            user_id=user_id,
            tenant_id=login_request.tenant_id,
            csrf_token=csrf_token
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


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
        if auth_context:
            # Invalidate session
            await session_manager.invalidate_session(auth_context.session_id)
            logger.info(f"User {auth_context.user_id} logged out")
        
        # Clear session cookie using middleware
        if auth_middleware_instance:
            auth_middleware_instance.create_logout_response(response)
        
        return LogoutResponse(
            success=True,
            message="Logout successful"
        )
        
    except Exception as e:
        logger.error(f"Logout error: {e}", exc_info=True)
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
                SELECT id, email, tenant_id, created_at
                FROM users
                WHERE id = ? AND tenant_id = ?
            """, (auth_context.user_id, auth_context.tenant_id))
            
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found")
            
            user_id, email, tenant_id, created_at = row
            
            return {
                "user_id": user_id,
                "email": email,
                "tenant_id": tenant_id,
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
    
    Args:
        auth_context: Current authentication context
        
    Returns:
        CSRF token
    """
    # Use the new security middleware CSRF token generation
    from middleware.security_middleware import generate_csrf_token_for_user
    
    csrf_token = generate_csrf_token_for_user(auth_context)
    
    return {
        "csrf_token": csrf_token
    }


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


async def _validate_credentials(email: str, password: str, tenant_id: str) -> Optional[str]:
    """
    Validate user credentials against database.
    
    In production, this would:
    1. Hash the provided password
    2. Compare against stored hash
    3. Use proper password hashing (bcrypt, scrypt, etc.)
    
    Args:
        email: User email
        password: User password (plaintext)
        tenant_id: Tenant ID
        
    Returns:
        User ID if valid, None otherwise
    """
    try:
        async with get_db_context() as db:
            cursor = await db.execute("""
                SELECT id FROM users 
                WHERE email = ? AND tenant_id = ?
            """, (email, tenant_id))
            
            row = await cursor.fetchone()
            if row:
                # In production, verify password hash here
                # For now, accept any password for existing users
                return row[0]
            
            # For demo purposes, create user if they don't exist
            user_id = f"user_{hash(email) % 100000}"
            await db.execute("""
                INSERT OR IGNORE INTO users (id, email, tenant_id, created_at)
                VALUES (?, ?, ?, ?)
            """, (user_id, email, tenant_id, datetime.utcnow()))
            await db.commit()
            
            return user_id
            
    except Exception as e:
        logger.error(f"Error validating credentials: {e}", exc_info=True)
        return None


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