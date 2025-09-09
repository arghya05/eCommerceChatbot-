"""
Debug configuration for enabling detailed logging and tracing.
"""

import logging
import sys
import os
from pathlib import Path
from typing import Dict, Any

def setup_debug_logging(level: str = "DEBUG") -> None:
    """
    Setup comprehensive debug logging for the application.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.DEBUG)
    
    # Create formatter with detailed information
    formatter = logging.Formatter(
        fmt='%(asctime)s | %(levelname)-8s | %(name)-30s | %(funcName)-20s:%(lineno)-4d | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Setup root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler for persistent logs
    # Create logs directory if it doesn't exist
    current_dir = Path(__file__).parent
    project_root = current_dir.parent  # Go up from backend/ to project root
    log_dir = project_root / 'logs'
    log_dir.mkdir(exist_ok=True)
    
    log_file_path = log_dir / 'debug.log'
    file_handler = logging.FileHandler(str(log_file_path), mode='a')
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
    
    # Set specific logger levels for detailed tracing
    debug_loggers = [
        'langgraph_flow',
        'services.rag_service',
        'services.enhanced_rag_service', 
        'services.openrouter_service',
        'services.assemblyai_service',
        'routers.websocket',
        'services.cache_service',
        'main',
        'uvicorn.access'
    ]
    
    for logger_name in debug_loggers:
        logger = logging.getLogger(logger_name)
        logger.setLevel(numeric_level)
    
    print(f"🔍 Debug logging enabled at {level} level")
    print(f"📝 Logs will be written to: logs/debug.log")
    print(f"🎯 Detailed tracing enabled for: {', '.join(debug_loggers)}")


def enable_function_tracing() -> None:
    """
    Enable function call tracing for debugging.
    WARNING: This can be very verbose!
    """
    import functools
    import inspect
    
    def trace_calls(func):
        """Decorator to trace function calls."""
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger = logging.getLogger(func.__module__)
            
            # Get function signature
            sig = inspect.signature(func)
            bound_args = sig.bind(*args, **kwargs)
            bound_args.apply_defaults()
            
            # Log function entry
            args_str = ', '.join(f'{k}={v}' for k, v in bound_args.arguments.items())
            logger.debug(f"🔵 ENTER {func.__name__}({args_str})")
            
            try:
                result = func(*args, **kwargs)
                logger.debug(f"🟢 EXIT  {func.__name__} -> {type(result).__name__}")
                return result
            except Exception as e:
                logger.debug(f"🔴 ERROR {func.__name__} -> {type(e).__name__}: {e}")
                raise
        
        return wrapper
    
    # Apply tracing to specific modules (be selective to avoid noise)
    modules_to_trace = [
        'services.rag_service',
        'langgraph_flow'
    ]
    
    for module_name in modules_to_trace:
        try:
            module = sys.modules.get(module_name)
            if module:
                for name in dir(module):
                    obj = getattr(module, name)
                    if callable(obj) and not name.startswith('_'):
                        setattr(module, name, trace_calls(obj))
        except Exception as e:
            print(f"Could not trace module {module_name}: {e}")


def setup_request_tracing() -> Dict[str, Any]:
    """
    Setup request tracing middleware configuration.
    
    Returns:
        Configuration dict for request tracing
    """
    return {
        "trace_requests": True,
        "trace_responses": True,
        "trace_websockets": True,
        "log_request_body": True,
        "log_response_body": False,  # Can be large
        "max_body_size": 1000  # Limit logged body size
    }


def enable_sql_tracing() -> None:
    """Enable SQL query tracing if using SQLAlchemy."""
    sql_logger = logging.getLogger('sqlalchemy.engine')
    sql_logger.setLevel(logging.INFO)
    
    # Log all SQL statements
    sql_logger = logging.getLogger('sqlalchemy.engine.Engine')
    sql_logger.setLevel(logging.INFO)


def create_debug_endpoints(app) -> None:
    """
    Add debug endpoints to the FastAPI app.
    
    Args:
        app: FastAPI application instance
    """
    
    @app.get("/debug/health")
    async def debug_health():
        """Debug health check with detailed info."""
        return {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "debug_mode": True,
            "logging_level": logging.getLogger().level,
            "active_loggers": [
                name for name in logging.Logger.manager.loggerDict.keys()
                if not name.startswith('_')
            ][:20]  # Limit output
        }
    
    @app.get("/debug/logs/recent")
    async def debug_recent_logs():
        """Get recent log entries."""
        try:
            current_dir = Path(__file__).parent
            project_root = current_dir.parent
            log_file_path = project_root / 'logs' / 'debug.log'
            
            with open(log_file_path, 'r') as f:
                lines = f.readlines()
                return {
                    "recent_logs": lines[-50:],  # Last 50 lines
                    "total_lines": len(lines)
                }
        except FileNotFoundError:
            return {"error": "Debug log file not found"}
        except Exception as e:
            return {"error": f"Could not read log file: {str(e)}"}
    
    @app.get("/debug/cache/stats")
    async def debug_cache_stats():
        """Get cache statistics."""
        from services.cache_service import cache_service
        return await cache_service.get_stats()
    
    @app.get("/debug/rag/stats")
    async def debug_rag_stats():
        """Get RAG service statistics."""
        from services.rag_service import rag_service
        if rag_service:
            return await rag_service.health_check()
        return {"error": "RAG service not available"}


# Environment-based debug configuration
def should_enable_debug() -> bool:
    """Check if debug mode should be enabled based on environment."""
    return (
        os.getenv('DEBUG', 'false').lower() == 'true' or
        os.getenv('ENVIRONMENT', 'development').lower() == 'development' or
        '--debug' in sys.argv
    )


if __name__ == "__main__":
    # Test debug configuration
    setup_debug_logging("DEBUG")
    logger = logging.getLogger(__name__)
    logger.info("Debug configuration test successful!")