"""
FastAPI application entrypoint for the e-commerce chatbot backend.
"""
import logging
import asyncio
import os
from contextlib import asynccontextmanager
from typing import Dict, Any
from datetime import datetime
from pathlib import Path
import secrets

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import init_db, db_manager
from services.session_manager import session_manager
from services.cache_service import cache_service
from middleware.auth_middleware import AuthMiddleware
from middleware.logging_middleware import LoggingMiddleware
from utils.logging import setup_structured_logging
from utils.errors import create_error_handler, ServiceError
from routers import auth
from routers.auth import set_auth_middleware
from config import get_settings, validate_required_config
from migrations import MigrationManager

# Load environment variables from .env if present (enables OPENROUTER_API_KEY, etc.)
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# Setup debug logging if enabled
try:
    from debug_config import setup_debug_logging, should_enable_debug, create_debug_endpoints
    if should_enable_debug():
        setup_debug_logging("DEBUG")
        print("🔍 Debug mode enabled - detailed logging active")
except Exception as e:
    print(f"⚠️  Could not enable debug mode: {e}")
    # Define fallback functions
    def should_enable_debug():
        return False
    def create_debug_endpoints(app):
        pass

# Set up structured logging
log_level = os.getenv("LOG_LEVEL", "INFO")
setup_structured_logging(log_level)
logger = logging.getLogger(__name__)


async def ensure_demo_user(logger: logging.Logger, settings) -> None:
    """Create a verified demo user in development/debug for easier testing."""
    try:
        from services.password_service import PasswordService
        from database import get_db_context

        email = os.getenv("DEMO_USER_EMAIL", "demo@kiroe.com").lower().strip()
        password = os.getenv("DEMO_USER_PASSWORD", "DemoPassword123!")
        tenant_id = os.getenv("DEMO_TENANT_ID", "default")

        async with get_db_context() as db:
            # If users table is empty, seed demo user (bootstrap)
            try:
                cursor = await db.execute("SELECT COUNT(*) FROM users")
                (user_count,) = await cursor.fetchone()
            except Exception:
                user_count = None

            if user_count == 0:
                logger.info("Users table is empty; seeding demo user for bootstrap")
                password_service = PasswordService()
                password_hash = password_service.hash_password(password)
                now = datetime.utcnow()
                user_id = f"user_demo_{secrets.token_urlsafe(8)}"
                await db.execute(
                    """
                    INSERT INTO users (id, email, password_hash, tenant_id, is_verified, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, email, password_hash, tenant_id, True, now, now)
                )
                await db.commit()
                logger.info(f"Created demo user {email} (tenant {tenant_id}) with verified status")
                return

            # Always ensure demo user exists for local development convenience
            cursor = await db.execute(
                "SELECT id FROM users WHERE email = ? AND tenant_id = ?",
                (email, tenant_id)
            )
            row = await cursor.fetchone()
            if row:
                logger.info(f"Demo user already exists for tenant {tenant_id}")
                return

            password_service = PasswordService()
            password_hash = password_service.hash_password(password)
            now = datetime.utcnow()
            user_id = f"user_demo_{secrets.token_urlsafe(8)}"

            await db.execute(
                """
                INSERT INTO users (id, email, password_hash, tenant_id, is_verified, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, email, password_hash, tenant_id, True, now, now)
            )
            await db.commit()
            logger.info(f"Created demo user {email} (tenant {tenant_id}) with verified status")
    except Exception as e:
        logger.warning(f"Could not create demo user: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown tasks."""
    # Startup
    logger.info("Starting e-commerce chatbot backend...")
    
    try:
        # Load and validate configuration
        settings = get_settings()
        logger.info(f"Running in {settings.environment} environment")
        
        # Validate required configuration
        missing_config = validate_required_config()
        if missing_config:
            logger.warning(f"Missing configuration: {', '.join(missing_config)}")
            logger.warning("Some features may not work properly without proper configuration")
        
        # Run database migrations
        db_path = Path(settings.database_url.replace("sqlite:///", ""))
        migration_manager = MigrationManager(db_path)
        await migration_manager.apply_migrations()
        logger.info("Database migrations completed successfully")
        
        # Initialize database
        await init_db()
        logger.info("Database initialized successfully")

        # Seed demo user for development/debugging
        await ensure_demo_user(logger, settings)
        
        # Start session cleanup task
        session_manager.start_cleanup_task()
        logger.info("Session manager started")
        
        # Start cache cleanup task
        cache_service.start_cleanup_task()
        logger.info("Cache service started")
        
        # Initialize demo data if needed
        try:
            from init_demo_data import initialize_demo_tenant
            from services.rag_service import rag_service
            
            # Check if demo tenant already has data
            try:
                stats = await rag_service.get_tenant_stats("demo_tenant")
                if stats.get("index_size", 0) == 0:
                    logger.info("Initializing demo tenant data...")
                    await initialize_demo_tenant()
                    logger.info("Demo tenant data initialized")
                else:
                    logger.info(f"Demo tenant already has {stats['index_size']} products")
            except Exception as e:
                logger.warning(f"Could not check demo tenant stats, initializing anyway: {e}")
                await initialize_demo_tenant()
                logger.info("Demo tenant data initialized")
                
        except Exception as e:
            logger.warning(f"Failed to initialize demo data: {e}")
            # Don't fail startup if demo data initialization fails
        
        logger.info("Application startup completed")
        
    except Exception as e:
        logger.error(f"Failed to start application: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down e-commerce chatbot backend...")
    
    try:
        # Stop session cleanup task
        await session_manager.stop_cleanup_task()
        logger.info("Session manager stopped")
        
        # Stop cache cleanup task
        await cache_service.stop_cleanup_task()
        logger.info("Cache service stopped")
        
        logger.info("Application shutdown completed")
        
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")


# Load settings
settings = get_settings()

# Create FastAPI application
app = FastAPI(
    title="E-commerce Chatbot API",
    description="Interactive e-commerce catalog chatbot with voice and text support",
    version="1.0.0",
    lifespan=lifespan,
    debug=settings.debug
)

# Configure CORS with settings
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Add logging middleware (must be first to capture all requests)
app.add_middleware(LoggingMiddleware)

# Add debug endpoints if debug mode is enabled
if should_enable_debug():
    create_debug_endpoints(app)

# Add security middleware for input validation and CSRF protection
from middleware.security_middleware import SecurityMiddleware
app.add_middleware(SecurityMiddleware)

# Add rate limiting middleware
from middleware.rate_limit_middleware import RateLimitMiddleware
app.add_middleware(RateLimitMiddleware)

# Create and add authentication middleware
# Use secure cookie settings based on environment
cookie_name = settings.session_cookie_name
if settings.is_production and not cookie_name.startswith("__Host-"):
    cookie_name = f"__Host-{cookie_name}"

# Determine if running against localhost origins to allow insecure cookies for dev
cors_origins = settings.get_cors_origins()
is_localhost = any(origin.startswith("http://localhost") or origin.startswith("http://127.0.0.1") for origin in cors_origins)
cookie_secure = False if is_localhost else settings.is_production

# If not using secure cookies, __Host- prefix is invalid. Use plain cookie name.
if not cookie_secure and cookie_name.startswith("__Host-"):
    cookie_name = settings.session_cookie_name

auth_middleware = AuthMiddleware(
    app=app,
    cookie_name=cookie_name,
    cookie_secure=cookie_secure,
    cookie_samesite="lax"
)
# Install middleware with the same cookie configuration so request parsing matches response cookie
app.add_middleware(
    AuthMiddleware,
    cookie_name=cookie_name,
    cookie_secure=cookie_secure,
    cookie_samesite="lax"
)

# Add comprehensive error handler
error_handler = create_error_handler(logger)
app.add_exception_handler(ServiceError, error_handler)
app.add_exception_handler(HTTPException, error_handler)
app.add_exception_handler(Exception, error_handler)

# Set auth middleware instance for routers
set_auth_middleware(auth_middleware)

# Initialize authentication service with configuration
from routers.auth import initialize_auth_service
initialize_auth_service()

# Include routers
app.include_router(auth.router)

# Import and include WebSocket router
from routers import websocket
app.include_router(websocket.router)

# Import and include Voice router
from routers import voice
app.include_router(voice.router)

# Import and include Monitoring router
from routers import monitoring
app.include_router(monitoring.router)


@app.get("/")
async def root() -> Dict[str, str]:
    """Root endpoint."""
    return {"message": "E-commerce Chatbot API", "version": "1.0.0"}


@app.get("/health")
async def health_check() -> Dict[str, Any]:
    """Health check endpoint for monitoring and load balancers."""
    try:
        from services.health_service import health_service
        
        # Use the comprehensive health service
        health_summary = await health_service.get_health_summary()
        
        # Determine HTTP status code based on health
        overall_status = health_summary["overall_status"]
        if overall_status in ["healthy", "degraded"]:
            status_code = 200
        else:  # unhealthy or unknown
            status_code = 503
        
        # Return simplified response for basic health check
        response_data = {
            "status": overall_status,
            "timestamp": health_summary["timestamp"],
            "version": "1.0.0"
        }
        
        if status_code == 503:
            return JSONResponse(status_code=status_code, content=response_data)
        else:
            return response_data
        
    except Exception as e:
        logger.error(f"Health check failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "timestamp": datetime.utcnow().isoformat(),
                "error": "Health check failed",
                "version": "1.0.0"
            }
        )


@app.get("/cache/stats")
async def cache_stats(request: Request) -> Dict[str, Any]:
    """Get cache statistics (requires authentication)."""
    # Check if user is authenticated
    if not hasattr(request.state, 'auth') or not request.state.auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    try:
        stats = await cache_service.get_stats()
        return {
            "cache_statistics": stats,
            "timestamp": "2024-01-01T00:00:00Z"  # Would use actual timestamp
        }
    except Exception as e:
        logger.error(f"Failed to get cache stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve cache statistics")


@app.post("/cache/invalidate/{tenant_id}")
async def invalidate_tenant_cache(tenant_id: str, request: Request) -> Dict[str, Any]:
    """Invalidate all cache entries for a tenant (requires authentication)."""
    # Check if user is authenticated and belongs to the tenant
    if not hasattr(request.state, 'auth') or not request.state.auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    auth_context = request.state.auth
    if auth_context.tenant_id != tenant_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    try:
        count = await cache_service.invalidate_tenant(tenant_id)
        return {
            "message": f"Invalidated {count} cache entries for tenant {tenant_id}",
            "entries_invalidated": count,
            "timestamp": "2024-01-01T00:00:00Z"
        }
    except Exception as e:
        logger.error(f"Failed to invalidate tenant cache: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to invalidate cache")


# Exception handlers are now configured above with comprehensive error handling


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )