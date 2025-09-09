"""
Tests for the health service.

Tests health check functionality for all service dependencies.
"""
import pytest
import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from services.health_service import HealthService, HealthStatus, HealthCheck


class TestHealthService:
    """Test cases for HealthService."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.health_service = HealthService()
    
    def test_initialization(self):
        """Test health service initialization."""
        assert self.health_service is not None
        assert self.health_service.last_check_time is None
        assert self.health_service.cached_results == {}
        assert self.health_service.cache_ttl == timedelta(seconds=30)
    
    @pytest.mark.asyncio
    async def test_health_check_creation(self):
        """Test HealthCheck model creation."""
        check = HealthCheck(
            name="test_service",
            status=HealthStatus.HEALTHY,
            message="Service is healthy",
            response_time_ms=50.0,
            details={"version": "1.0.0"}
        )
        
        assert check.name == "test_service"
        assert check.status == HealthStatus.HEALTHY
        assert check.message == "Service is healthy"
        assert check.response_time_ms == 50.0
        assert check.details == {"version": "1.0.0"}
        assert isinstance(check.timestamp, datetime)
        
        # Test to_dict conversion
        check_dict = check.to_dict()
        assert check_dict["status"] == "healthy"
        assert check_dict["message"] == "Service is healthy"
        assert check_dict["response_time_ms"] == 50.0
        assert check_dict["details"] == {"version": "1.0.0"}
        assert "timestamp" in check_dict
    
    @pytest.mark.asyncio
    async def test_database_health_check_success(self):
        """Test successful database health check."""
        with patch('services.health_service.db_manager') as mock_db:
            # Mock successful database connection
            mock_db.health_check.return_value = True
            
            # Mock database connection and query
            mock_conn = AsyncMock()
            mock_conn.execute.return_value = None
            mock_conn.fetchone.return_value = (1,)
            mock_db.get_connection.return_value.__aenter__.return_value = mock_conn
            
            # Run health check
            check = await self.health_service._check_database()
            
            assert check.name == "database"
            assert check.status == HealthStatus.HEALTHY
            assert "Database connection healthy" in check.message
            assert check.response_time_ms is not None
            assert check.response_time_ms > 0
    
    @pytest.mark.asyncio
    async def test_database_health_check_failure(self):
        """Test failed database health check."""
        with patch('services.health_service.db_manager') as mock_db:
            # Mock failed database connection
            mock_db.health_check.return_value = False
            
            # Run health check
            check = await self.health_service._check_database()
            
            assert check.name == "database"
            assert check.status == HealthStatus.UNHEALTHY
            assert "Database connection failed" in check.message
    
    @pytest.mark.asyncio
    async def test_database_health_check_exception(self):
        """Test database health check with exception."""
        with patch('services.health_service.db_manager') as mock_db:
            # Mock exception during health check
            mock_db.health_check.side_effect = Exception("Connection timeout")
            
            # Run health check
            check = await self.health_service._check_database()
            
            assert check.name == "database"
            assert check.status == HealthStatus.UNHEALTHY
            assert "Database error: Connection timeout" in check.message
    
    @pytest.mark.asyncio
    async def test_openrouter_api_health_check_success(self):
        """Test successful OpenRouter API health check."""
        with patch.dict(os.environ, {
            'OPENROUTER_API_KEY': 'test_key',
            'OPENROUTER_BASE_URL': 'https://test.openrouter.ai/api/v1'
        }):
            with patch('httpx.AsyncClient') as mock_client:
                # Mock successful API response
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {"data": [{"id": "model1"}, {"id": "model2"}]}
                
                mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
                
                # Run health check
                check = await self.health_service._check_openrouter_api()
                
                assert check.name == "openrouter_api"
                assert check.status == HealthStatus.HEALTHY
                assert "OpenRouter API accessible" in check.message
                assert check.details["models_available"] == 2
    
    @pytest.mark.asyncio
    async def test_openrouter_api_health_check_missing_config(self):
        """Test OpenRouter API health check with missing configuration."""
        with patch.dict(os.environ, {}, clear=True):
            # Run health check
            check = await self.health_service._check_openrouter_api()
            
            assert check.name == "openrouter_api"
            assert check.status == HealthStatus.UNHEALTHY
            assert "OpenRouter API key not configured" in check.message
    
    @pytest.mark.asyncio
    async def test_azure_openai_health_check_success(self):
        """Test successful Azure OpenAI health check."""
        with patch.dict(os.environ, {
            'AZURE_OPENAI_API_KEY': 'test_key',
            'AZURE_OPENAI_ENDPOINT': 'https://test.openai.azure.com'
        }):
            with patch('httpx.AsyncClient') as mock_client:
                # Mock successful API response
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {"data": [{"id": "deployment1"}]}
                
                mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
                
                # Run health check
                check = await self.health_service._check_azure_openai()
                
                assert check.name == "azure_openai"
                assert check.status == HealthStatus.HEALTHY
                assert "Azure OpenAI service accessible" in check.message
    
    @pytest.mark.asyncio
    async def test_faiss_indexes_health_check_no_directory(self):
        """Test FAISS health check when directory doesn't exist."""
        with patch('os.path.exists') as mock_exists:
            mock_exists.return_value = False
            
            # Run health check
            check = await self.health_service._check_faiss_indexes()
            
            assert check.name == "faiss_indexes"
            assert check.status == HealthStatus.DEGRADED
            assert "FAISS directory not found" in check.message
    
    @pytest.mark.asyncio
    async def test_faiss_indexes_health_check_with_indexes(self):
        """Test FAISS health check with existing indexes."""
        with patch('os.path.exists') as mock_exists, \
             patch('os.listdir') as mock_listdir, \
             patch('os.statvfs') as mock_statvfs:
            
            mock_exists.return_value = True
            mock_listdir.return_value = ['tenant1.index', 'tenant2.index', 'other.txt']
            
            # Mock disk space (1GB free)
            mock_stat = MagicMock()
            mock_stat.f_bavail = 1024 * 1024  # 1GB in blocks
            mock_stat.f_frsize = 1024  # 1KB block size
            mock_statvfs.return_value = mock_stat
            
            # Run health check
            check = await self.health_service._check_faiss_indexes()
            
            assert check.name == "faiss_indexes"
            assert check.status == HealthStatus.HEALTHY
            assert "2 indexes found" in check.message
            assert check.details["index_count"] == 2
            assert check.details["free_space_mb"] == 1024.0
    
    @pytest.mark.asyncio
    async def test_disk_space_health_check_healthy(self):
        """Test disk space health check with healthy usage."""
        with patch('os.statvfs') as mock_statvfs:
            # Mock disk space (50% usage)
            mock_stat = MagicMock()
            mock_stat.f_blocks = 2000  # Total blocks
            mock_stat.f_bavail = 1000  # Available blocks
            mock_stat.f_frsize = 1024 * 1024  # 1MB block size
            mock_statvfs.return_value = mock_stat
            
            # Run health check
            check = await self.health_service._check_disk_space()
            
            assert check.name == "disk_space"
            assert check.status == HealthStatus.HEALTHY
            assert "50.0% used" in check.message
            assert check.details["usage_percent"] == 50.0
    
    @pytest.mark.asyncio
    async def test_disk_space_health_check_degraded(self):
        """Test disk space health check with high usage."""
        with patch('os.statvfs') as mock_statvfs:
            # Mock disk space (90% usage)
            mock_stat = MagicMock()
            mock_stat.f_blocks = 1000  # Total blocks
            mock_stat.f_bavail = 100   # Available blocks
            mock_stat.f_frsize = 1024 * 1024  # 1MB block size
            mock_statvfs.return_value = mock_stat
            
            # Run health check
            check = await self.health_service._check_disk_space()
            
            assert check.name == "disk_space"
            assert check.status == HealthStatus.DEGRADED
            assert "90.0% used" in check.message
    
    @pytest.mark.asyncio
    async def test_disk_space_health_check_critical(self):
        """Test disk space health check with critical usage."""
        with patch('os.statvfs') as mock_statvfs:
            # Mock disk space (98% usage)
            mock_stat = MagicMock()
            mock_stat.f_blocks = 1000  # Total blocks
            mock_stat.f_bavail = 20    # Available blocks
            mock_stat.f_frsize = 1024 * 1024  # 1MB block size
            mock_statvfs.return_value = mock_stat
            
            # Run health check
            check = await self.health_service._check_disk_space()
            
            assert check.name == "disk_space"
            assert check.status == HealthStatus.UNHEALTHY
            assert "98.0% used" in check.message
    
    @pytest.mark.asyncio
    async def test_memory_usage_health_check_with_psutil(self):
        """Test memory usage health check with psutil available."""
        with patch('psutil.virtual_memory') as mock_memory:
            # Mock memory info (70% usage)
            mock_mem = MagicMock()
            mock_mem.percent = 70.0
            mock_mem.available = 2 * 1024**3  # 2GB available
            mock_mem.total = 8 * 1024**3      # 8GB total
            mock_memory.return_value = mock_mem
            
            # Run health check
            check = await self.health_service._check_memory_usage()
            
            assert check.name == "memory_usage"
            assert check.status == HealthStatus.HEALTHY
            assert "70.0%" in check.message
            assert check.details["usage_percent"] == 70.0
    
    @pytest.mark.asyncio
    async def test_memory_usage_health_check_without_psutil(self):
        """Test memory usage health check without psutil."""
        with patch('psutil.virtual_memory', side_effect=ImportError("No module named 'psutil'")):
            # Run health check
            check = await self.health_service._check_memory_usage()
            
            assert check.name == "memory_usage"
            assert check.status == HealthStatus.UNKNOWN
            assert "psutil not installed" in check.message
    
    @pytest.mark.asyncio
    async def test_check_all_success(self):
        """Test comprehensive health check with all services healthy."""
        with patch.object(self.health_service, '_check_database') as mock_db, \
             patch.object(self.health_service, '_check_openrouter_api') as mock_or, \
             patch.object(self.health_service, '_check_azure_openai') as mock_ao, \
             patch.object(self.health_service, '_check_faiss_indexes') as mock_faiss, \
             patch.object(self.health_service, '_check_disk_space') as mock_disk, \
             patch.object(self.health_service, '_check_memory_usage') as mock_memory:
            
            # Mock all checks as healthy
            mock_db.return_value = HealthCheck("database", HealthStatus.HEALTHY, "OK")
            mock_or.return_value = HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK")
            mock_ao.return_value = HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK")
            mock_faiss.return_value = HealthCheck("faiss_indexes", HealthStatus.HEALTHY, "OK")
            mock_disk.return_value = HealthCheck("disk_space", HealthStatus.HEALTHY, "OK")
            mock_memory.return_value = HealthCheck("memory_usage", HealthStatus.HEALTHY, "OK")
            
            # Run comprehensive health check
            results = await self.health_service.check_all()
            
            assert len(results) == 6
            assert all(check.status == HealthStatus.HEALTHY for check in results.values())
    
    @pytest.mark.asyncio
    async def test_check_all_with_cache(self):
        """Test that cached results are returned when cache is valid."""
        # Set up cached results
        cached_check = HealthCheck("database", HealthStatus.HEALTHY, "Cached result")
        self.health_service.cached_results = {"database": cached_check}
        self.health_service.last_check_time = datetime.utcnow()
        
        # Run health check (should use cache)
        results = await self.health_service.check_all()
        
        assert len(results) == 1
        assert results["database"].message == "Cached result"
    
    @pytest.mark.asyncio
    async def test_check_all_force_refresh(self):
        """Test that force_refresh bypasses cache."""
        # Set up cached results
        cached_check = HealthCheck("database", HealthStatus.HEALTHY, "Cached result")
        self.health_service.cached_results = {"database": cached_check}
        self.health_service.last_check_time = datetime.utcnow()
        
        with patch.object(self.health_service, '_check_database') as mock_db, \
             patch.object(self.health_service, '_check_openrouter_api') as mock_or, \
             patch.object(self.health_service, '_check_azure_openai') as mock_ao, \
             patch.object(self.health_service, '_check_faiss_indexes') as mock_faiss, \
             patch.object(self.health_service, '_check_disk_space') as mock_disk, \
             patch.object(self.health_service, '_check_memory_usage') as mock_memory:
            
            # Mock fresh check
            mock_db.return_value = HealthCheck("database", HealthStatus.HEALTHY, "Fresh result")
            mock_or.return_value = HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK")
            mock_ao.return_value = HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK")
            mock_faiss.return_value = HealthCheck("faiss_indexes", HealthStatus.HEALTHY, "OK")
            mock_disk.return_value = HealthCheck("disk_space", HealthStatus.HEALTHY, "OK")
            mock_memory.return_value = HealthCheck("memory_usage", HealthStatus.HEALTHY, "OK")
            
            # Run health check with force refresh
            results = await self.health_service.check_all(force_refresh=True)
            
            assert results["database"].message == "Fresh result"
    
    def test_get_overall_status_healthy(self):
        """Test overall status calculation when all services are healthy."""
        checks = {
            "database": HealthCheck("database", HealthStatus.HEALTHY, "OK"),
            "openrouter_api": HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK"),
            "azure_openai": HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK")
        }
        
        status = self.health_service.get_overall_status(checks)
        assert status == HealthStatus.HEALTHY
    
    def test_get_overall_status_degraded(self):
        """Test overall status calculation when some services are degraded."""
        checks = {
            "database": HealthCheck("database", HealthStatus.HEALTHY, "OK"),
            "openrouter_api": HealthCheck("openrouter_api", HealthStatus.DEGRADED, "Slow"),
            "azure_openai": HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK")
        }
        
        status = self.health_service.get_overall_status(checks)
        assert status == HealthStatus.DEGRADED
    
    def test_get_overall_status_unhealthy_critical_service(self):
        """Test overall status when critical service is unhealthy."""
        checks = {
            "database": HealthCheck("database", HealthStatus.UNHEALTHY, "Failed"),
            "openrouter_api": HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK"),
            "azure_openai": HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK")
        }
        
        status = self.health_service.get_overall_status(checks)
        assert status == HealthStatus.UNHEALTHY
    
    def test_get_overall_status_degraded_non_critical(self):
        """Test overall status when non-critical service is unhealthy."""
        checks = {
            "database": HealthCheck("database", HealthStatus.HEALTHY, "OK"),
            "openrouter_api": HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK"),
            "azure_openai": HealthCheck("azure_openai", HealthStatus.HEALTHY, "OK"),
            "disk_space": HealthCheck("disk_space", HealthStatus.UNHEALTHY, "Full")
        }
        
        status = self.health_service.get_overall_status(checks)
        assert status == HealthStatus.DEGRADED
    
    @pytest.mark.asyncio
    async def test_get_health_summary(self):
        """Test comprehensive health summary generation."""
        with patch.object(self.health_service, 'check_all') as mock_check_all, \
             patch('services.health_service.metrics_service') as mock_metrics:
            
            # Mock health checks
            mock_check_all.return_value = {
                "database": HealthCheck("database", HealthStatus.HEALTHY, "OK"),
                "openrouter_api": HealthCheck("openrouter_api", HealthStatus.HEALTHY, "OK")
            }
            
            # Mock metrics
            mock_metrics.get_health_metrics.return_value = {
                "authentication": {"success_rate_percent": 95.0},
                "websockets": {"active_connections": 5}
            }
            
            # Get health summary
            summary = await self.health_service.get_health_summary()
            
            assert "overall_status" in summary
            assert "timestamp" in summary
            assert "checks" in summary
            assert "metrics" in summary
            assert "cache_info" in summary
            
            assert summary["overall_status"] == "healthy"
            assert len(summary["checks"]) == 2