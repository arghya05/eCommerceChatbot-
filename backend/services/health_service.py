"""
Health check service for monitoring service dependencies.

This service provides comprehensive health checks for all external dependencies
including database, external APIs, FAISS indexes, and system resources.
"""
import asyncio
import logging
import time
import os
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

import httpx
import aiosqlite

from services.metrics_service import metrics_service

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health check status enumeration."""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


@dataclass
class HealthCheck:
    """Individual health check result."""
    name: str
    status: HealthStatus
    message: str
    response_time_ms: Optional[float] = None
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert health check to dictionary."""
        result = {
            "status": self.status.value,
            "message": self.message,
            "timestamp": self.timestamp.isoformat()
        }
        
        if self.response_time_ms is not None:
            result["response_time_ms"] = self.response_time_ms
        
        if self.details:
            result["details"] = self.details
        
        return result


class HealthService:
    """
    Comprehensive health monitoring service.
    
    Monitors:
    - Database connectivity and performance
    - External API availability (OpenRouter, Azure OpenAI)
    - FAISS index accessibility
    - System resources and disk space
    - Service dependencies
    """
    
    def __init__(self):
        self.last_check_time = None
        self.cached_results: Dict[str, HealthCheck] = {}
        self.cache_ttl = timedelta(seconds=30)  # Cache results for 30 seconds
        
        logger.info("Health service initialized")
    
    async def check_all(self, force_refresh: bool = False) -> Dict[str, HealthCheck]:
        """
        Perform all health checks.
        
        Args:
            force_refresh: If True, bypass cache and perform fresh checks
            
        Returns:
            Dictionary of health check results
        """
        now = datetime.utcnow()
        
        # Use cached results if available and not expired
        if (not force_refresh and 
            self.last_check_time and 
            now - self.last_check_time < self.cache_ttl and 
            self.cached_results):
            logger.debug("Returning cached health check results")
            return self.cached_results
        
        logger.info("Performing comprehensive health checks")
        start_time = time.time()
        
        # Run all health checks concurrently
        checks = await asyncio.gather(
            self._check_database(),
            self._check_openrouter_api(),
            self._check_azure_openai(),
            self._check_faiss_indexes(),
            self._check_disk_space(),
            self._check_memory_usage(),
            return_exceptions=True
        )
        
        # Process results
        results = {}
        check_names = [
            "database",
            "openrouter_api", 
            "azure_openai",
            "faiss_indexes",
            "disk_space",
            "memory_usage"
        ]
        
        for i, check in enumerate(checks):
            name = check_names[i]
            if isinstance(check, Exception):
                logger.error(f"Health check {name} failed with exception: {check}")
                results[name] = HealthCheck(
                    name=name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Health check failed: {str(check)}"
                )
            else:
                results[name] = check
        
        # Update cache
        self.cached_results = results
        self.last_check_time = now
        
        total_time = (time.time() - start_time) * 1000
        logger.info(f"Health checks completed in {total_time:.2f}ms")
        
        return results
    
    async def _check_database(self) -> HealthCheck:
        """Check database connectivity and performance."""
        start_time = time.time()
        
        try:
            # Import here to avoid circular imports
            from database import db_manager
            
            # Test basic connectivity
            is_healthy = await db_manager.health_check()
            
            if not is_healthy:
                return HealthCheck(
                    name="database",
                    status=HealthStatus.UNHEALTHY,
                    message="Database connection failed",
                    response_time_ms=(time.time() - start_time) * 1000
                )
            
            # Test query performance
            query_start = time.time()
            async with db_manager.get_connection_context() as conn:
                cursor = await conn.execute("SELECT 1")
                await cursor.fetchone()
            query_time = (time.time() - query_start) * 1000
            
            response_time = (time.time() - start_time) * 1000
            
            # Determine status based on response time
            if response_time > 1000:  # > 1 second
                status = HealthStatus.DEGRADED
                message = f"Database responding slowly ({response_time:.2f}ms)"
            else:
                status = HealthStatus.HEALTHY
                message = "Database connection healthy"
            
            return HealthCheck(
                name="database",
                status=status,
                message=message,
                response_time_ms=response_time,
                details={
                    "query_time_ms": query_time,
                    "connection_pool_size": getattr(db_manager, 'pool_size', 'unknown')
                }
            )
            
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return HealthCheck(
                name="database",
                status=HealthStatus.UNHEALTHY,
                message=f"Database error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _check_openrouter_api(self) -> HealthCheck:
        """Check OpenRouter API availability."""
        start_time = time.time()
        
        try:
            api_key = os.getenv("OPENROUTER_API_KEY")
            base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
            
            if not api_key:
                return HealthCheck(
                    name="openrouter_api",
                    status=HealthStatus.UNHEALTHY,
                    message="OpenRouter API key not configured"
                )
            
            # Test API connectivity with a simple request
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{base_url}/models",
                    headers={"Authorization": f"Bearer {api_key}"}
                )
                
                response_time = (time.time() - start_time) * 1000
                
                if response.status_code == 200:
                    return HealthCheck(
                        name="openrouter_api",
                        status=HealthStatus.HEALTHY,
                        message="OpenRouter API accessible",
                        response_time_ms=response_time,
                        details={
                            "status_code": response.status_code,
                            "models_available": len(response.json().get("data", []))
                        }
                    )
                else:
                    return HealthCheck(
                        name="openrouter_api",
                        status=HealthStatus.DEGRADED,
                        message=f"OpenRouter API returned status {response.status_code}",
                        response_time_ms=response_time,
                        details={"status_code": response.status_code}
                    )
                    
        except httpx.TimeoutException:
            return HealthCheck(
                name="openrouter_api",
                status=HealthStatus.UNHEALTHY,
                message="OpenRouter API timeout",
                response_time_ms=(time.time() - start_time) * 1000
            )
        except Exception as e:
            logger.error(f"OpenRouter API health check failed: {e}")
            return HealthCheck(
                name="openrouter_api",
                status=HealthStatus.UNHEALTHY,
                message=f"OpenRouter API error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _check_azure_openai(self) -> HealthCheck:
        """Check Azure OpenAI service availability."""
        start_time = time.time()
        
        try:
            api_key = os.getenv("AZURE_OPENAI_API_KEY")
            endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
            
            if not api_key or not endpoint:
                return HealthCheck(
                    name="azure_openai",
                    status=HealthStatus.UNHEALTHY,
                    message="Azure OpenAI credentials not configured"
                )
            
            # Test API connectivity
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Use a simple API call to check availability
                response = await client.get(
                    f"{endpoint}/openai/deployments?api-version=2023-12-01-preview",
                    headers={"api-key": api_key}
                )
                
                response_time = (time.time() - start_time) * 1000
                
                if response.status_code == 200:
                    deployments = response.json().get("data", [])
                    return HealthCheck(
                        name="azure_openai",
                        status=HealthStatus.HEALTHY,
                        message="Azure OpenAI service accessible",
                        response_time_ms=response_time,
                        details={
                            "status_code": response.status_code,
                            "deployments_available": len(deployments)
                        }
                    )
                else:
                    return HealthCheck(
                        name="azure_openai",
                        status=HealthStatus.DEGRADED,
                        message=f"Azure OpenAI returned status {response.status_code}",
                        response_time_ms=response_time,
                        details={"status_code": response.status_code}
                    )
                    
        except httpx.TimeoutException:
            return HealthCheck(
                name="azure_openai",
                status=HealthStatus.UNHEALTHY,
                message="Azure OpenAI service timeout",
                response_time_ms=(time.time() - start_time) * 1000
            )
        except Exception as e:
            logger.error(f"Azure OpenAI health check failed: {e}")
            return HealthCheck(
                name="azure_openai",
                status=HealthStatus.UNHEALTHY,
                message=f"Azure OpenAI error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _check_faiss_indexes(self) -> HealthCheck:
        """Check FAISS index accessibility and performance."""
        start_time = time.time()
        
        try:
            faiss_dir = "./faiss"
            
            # Check if FAISS directory exists
            if not os.path.exists(faiss_dir):
                return HealthCheck(
                    name="faiss_indexes",
                    status=HealthStatus.DEGRADED,
                    message="FAISS directory not found (will be created on first use)",
                    response_time_ms=(time.time() - start_time) * 1000
                )
            
            # Count available index files
            index_files = [f for f in os.listdir(faiss_dir) if f.endswith('.index')]
            
            # Check disk space for FAISS directory
            stat = os.statvfs(faiss_dir)
            free_space_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024)
            
            response_time = (time.time() - start_time) * 1000
            
            if len(index_files) == 0:
                status = HealthStatus.DEGRADED
                message = "No FAISS indexes found (will be created on first query)"
            elif free_space_mb < 100:  # Less than 100MB free
                status = HealthStatus.DEGRADED
                message = f"Low disk space for FAISS indexes ({free_space_mb:.1f}MB free)"
            else:
                status = HealthStatus.HEALTHY
                message = f"FAISS indexes accessible ({len(index_files)} indexes found)"
            
            return HealthCheck(
                name="faiss_indexes",
                status=status,
                message=message,
                response_time_ms=response_time,
                details={
                    "index_count": len(index_files),
                    "free_space_mb": round(free_space_mb, 1),
                    "directory_path": faiss_dir
                }
            )
            
        except Exception as e:
            logger.error(f"FAISS health check failed: {e}")
            return HealthCheck(
                name="faiss_indexes",
                status=HealthStatus.UNHEALTHY,
                message=f"FAISS error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _check_disk_space(self) -> HealthCheck:
        """Check available disk space."""
        start_time = time.time()
        
        try:
            # Check disk space for current directory
            stat = os.statvfs(".")
            total_space_gb = (stat.f_blocks * stat.f_frsize) / (1024 ** 3)
            free_space_gb = (stat.f_bavail * stat.f_frsize) / (1024 ** 3)
            used_space_gb = total_space_gb - free_space_gb
            usage_percent = (used_space_gb / total_space_gb) * 100
            
            response_time = (time.time() - start_time) * 1000
            
            # Determine status based on usage
            if usage_percent > 95:
                status = HealthStatus.UNHEALTHY
                message = f"Critical disk space: {usage_percent:.1f}% used"
            elif usage_percent > 85:
                status = HealthStatus.DEGRADED
                message = f"Low disk space: {usage_percent:.1f}% used"
            else:
                status = HealthStatus.HEALTHY
                message = f"Disk space healthy: {usage_percent:.1f}% used"
            
            return HealthCheck(
                name="disk_space",
                status=status,
                message=message,
                response_time_ms=response_time,
                details={
                    "total_gb": round(total_space_gb, 2),
                    "free_gb": round(free_space_gb, 2),
                    "used_gb": round(used_space_gb, 2),
                    "usage_percent": round(usage_percent, 1)
                }
            )
            
        except Exception as e:
            logger.error(f"Disk space health check failed: {e}")
            return HealthCheck(
                name="disk_space",
                status=HealthStatus.UNHEALTHY,
                message=f"Disk space check error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _check_memory_usage(self) -> HealthCheck:
        """Check system memory usage."""
        start_time = time.time()
        
        try:
            import psutil
            
            # Get memory information
            memory = psutil.virtual_memory()
            usage_percent = memory.percent
            available_gb = memory.available / (1024 ** 3)
            total_gb = memory.total / (1024 ** 3)
            
            response_time = (time.time() - start_time) * 1000
            
            # Determine status based on usage
            if usage_percent > 95:
                status = HealthStatus.UNHEALTHY
                message = f"Critical memory usage: {usage_percent:.1f}%"
            elif usage_percent > 85:
                status = HealthStatus.DEGRADED
                message = f"High memory usage: {usage_percent:.1f}%"
            else:
                status = HealthStatus.HEALTHY
                message = f"Memory usage healthy: {usage_percent:.1f}%"
            
            return HealthCheck(
                name="memory_usage",
                status=status,
                message=message,
                response_time_ms=response_time,
                details={
                    "total_gb": round(total_gb, 2),
                    "available_gb": round(available_gb, 2),
                    "usage_percent": round(usage_percent, 1)
                }
            )
            
        except ImportError:
            # psutil not available, return unknown status
            return HealthCheck(
                name="memory_usage",
                status=HealthStatus.UNKNOWN,
                message="Memory monitoring not available (psutil not installed)",
                response_time_ms=(time.time() - start_time) * 1000
            )
        except Exception as e:
            logger.error(f"Memory usage health check failed: {e}")
            return HealthCheck(
                name="memory_usage",
                status=HealthStatus.UNHEALTHY,
                message=f"Memory check error: {str(e)}",
                response_time_ms=(time.time() - start_time) * 1000
            )
    
    def get_overall_status(self, checks: Dict[str, HealthCheck]) -> HealthStatus:
        """
        Determine overall system health based on individual checks.
        
        Args:
            checks: Dictionary of health check results
            
        Returns:
            Overall health status
        """
        if not checks:
            return HealthStatus.UNKNOWN
        
        statuses = [check.status for check in checks.values()]
        
        # If any critical service is unhealthy, system is unhealthy
        critical_services = ["database", "openrouter_api", "azure_openai"]
        for service in critical_services:
            if service in checks and checks[service].status == HealthStatus.UNHEALTHY:
                return HealthStatus.UNHEALTHY
        
        # If any service is unhealthy, system is degraded
        if HealthStatus.UNHEALTHY in statuses:
            return HealthStatus.DEGRADED
        
        # If any service is degraded, system is degraded
        if HealthStatus.DEGRADED in statuses:
            return HealthStatus.DEGRADED
        
        # If all services are healthy, system is healthy
        if all(status == HealthStatus.HEALTHY for status in statuses):
            return HealthStatus.HEALTHY
        
        # Default to unknown if we can't determine status
        return HealthStatus.UNKNOWN
    
    async def get_health_summary(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Get comprehensive health summary.
        
        Args:
            force_refresh: If True, bypass cache and perform fresh checks
            
        Returns:
            Health summary with overall status and individual check results
        """
        checks = await self.check_all(force_refresh)
        overall_status = self.get_overall_status(checks)
        
        # Get metrics for additional context
        health_metrics = metrics_service.get_health_metrics()
        
        return {
            "overall_status": overall_status.value,
            "timestamp": datetime.utcnow().isoformat(),
            "checks": {name: check.to_dict() for name, check in checks.items()},
            "metrics": health_metrics,
            "cache_info": {
                "last_check": self.last_check_time.isoformat() if self.last_check_time else None,
                "cache_ttl_seconds": self.cache_ttl.total_seconds()
            }
        }


# Global health service instance
health_service = HealthService()