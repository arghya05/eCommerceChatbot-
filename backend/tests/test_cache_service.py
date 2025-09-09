"""
Tests for the cache service with tenant isolation and TTL-based expiration.
"""

import asyncio
import pytest
import time
from unittest.mock import AsyncMock, patch

from services.cache_service import CacheService, CacheType, CacheEntry
from services.cache_mixin import CacheMixin, cached_method, cache_invalidate_on_update


class TestCacheService:
    """Test cases for CacheService."""
    
    @pytest.fixture
    def cache_service(self):
        """Create a cache service for testing."""
        return CacheService(max_memory_mb=1, cleanup_interval_seconds=1)
    
    @pytest.mark.asyncio
    async def test_basic_cache_operations(self, cache_service):
        """Test basic cache set/get operations."""
        tenant_id = "tenant1"
        user_id = "user1"
        key = "test_key"
        value = {"data": "test_value"}
        
        # Test set
        result = await cache_service.set(tenant_id, key, value, CacheType.RESPONSE, user_id)
        assert result is True
        
        # Test get
        cached_value = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
        assert cached_value == value
        
        # Test miss
        missing_value = await cache_service.get(tenant_id, "missing_key", CacheType.RESPONSE, user_id)
        assert missing_value is None
    
    @pytest.mark.asyncio
    async def test_tenant_isolation(self, cache_service):
        """Test that tenants cannot access each other's cached data."""
        tenant1 = "tenant1"
        tenant2 = "tenant2"
        user_id = "user1"
        key = "shared_key"
        value1 = {"tenant": "1"}
        value2 = {"tenant": "2"}
        
        # Set values for both tenants
        await cache_service.set(tenant1, key, value1, CacheType.RESPONSE, user_id)
        await cache_service.set(tenant2, key, value2, CacheType.RESPONSE, user_id)
        
        # Verify isolation
        cached1 = await cache_service.get(tenant1, key, CacheType.RESPONSE, user_id)
        cached2 = await cache_service.get(tenant2, key, CacheType.RESPONSE, user_id)
        
        assert cached1 == value1
        assert cached2 == value2
        assert cached1 != cached2
    
    @pytest.mark.asyncio
    async def test_user_isolation(self, cache_service):
        """Test that users within the same tenant have isolated caches."""
        tenant_id = "tenant1"
        user1 = "user1"
        user2 = "user2"
        key = "shared_key"
        value1 = {"user": "1"}
        value2 = {"user": "2"}
        
        # Set values for both users
        await cache_service.set(tenant_id, key, value1, CacheType.RESPONSE, user1)
        await cache_service.set(tenant_id, key, value2, CacheType.RESPONSE, user2)
        
        # Verify isolation
        cached1 = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user1)
        cached2 = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user2)
        
        assert cached1 == value1
        assert cached2 == value2
        assert cached1 != cached2
    
    @pytest.mark.asyncio
    async def test_tenant_wide_cache(self, cache_service):
        """Test tenant-wide caching without user isolation."""
        tenant_id = "tenant1"
        key = "tenant_key"
        value = {"shared": "data"}
        
        # Set tenant-wide cache (no user_id)
        await cache_service.set(tenant_id, key, value, CacheType.PRODUCT_DATA)
        
        # Should be accessible without user_id
        cached_value = await cache_service.get(tenant_id, key, CacheType.PRODUCT_DATA)
        assert cached_value == value
        
        # Should not be accessible with user_id
        user_cached = await cache_service.get(tenant_id, key, CacheType.PRODUCT_DATA, "user1")
        assert user_cached is None
    
    @pytest.mark.asyncio
    async def test_ttl_expiration(self, cache_service):
        """Test TTL-based cache expiration."""
        tenant_id = "tenant1"
        user_id = "user1"
        key = "ttl_key"
        value = {"expires": "soon"}
        
        # Set with short TTL
        await cache_service.set(tenant_id, key, value, CacheType.RESPONSE, user_id, ttl_seconds=1)
        
        # Should be available immediately
        cached_value = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
        assert cached_value == value
        
        # Wait for expiration
        await asyncio.sleep(1.1)
        
        # Should be expired
        expired_value = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
        assert expired_value is None
    
    @pytest.mark.asyncio
    async def test_cache_invalidation(self, cache_service):
        """Test cache invalidation methods."""
        tenant1 = "tenant1"
        tenant2 = "tenant2"
        user1 = "user1"
        user2 = "user2"
        
        # Set up test data
        await cache_service.set(tenant1, "key1", "value1", CacheType.RESPONSE, user1)
        await cache_service.set(tenant1, "key2", "value2", CacheType.RESPONSE, user2)
        await cache_service.set(tenant2, "key1", "value3", CacheType.RESPONSE, user1)
        await cache_service.set(tenant1, "key3", "value4", CacheType.EMBEDDING)
        
        # Test user invalidation
        count = await cache_service.invalidate_user(tenant1, user1)
        assert count == 1
        
        # Verify user1's data is gone but user2's remains
        assert await cache_service.get(tenant1, "key1", CacheType.RESPONSE, user1) is None
        assert await cache_service.get(tenant1, "key2", CacheType.RESPONSE, user2) == "value2"
        assert await cache_service.get(tenant2, "key1", CacheType.RESPONSE, user1) == "value3"
        
        # Test tenant invalidation
        count = await cache_service.invalidate_tenant(tenant1)
        assert count == 2  # key2 and key3
        
        # Verify tenant1's data is gone but tenant2's remains
        assert await cache_service.get(tenant1, "key2", CacheType.RESPONSE, user2) is None
        assert await cache_service.get(tenant1, "key3", CacheType.EMBEDDING) is None
        assert await cache_service.get(tenant2, "key1", CacheType.RESPONSE, user1) == "value3"
    
    @pytest.mark.asyncio
    async def test_cache_type_invalidation(self, cache_service):
        """Test invalidation by cache type."""
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Set up different cache types
        await cache_service.set(tenant_id, "key1", "value1", CacheType.RESPONSE, user_id)
        await cache_service.set(tenant_id, "key2", "value2", CacheType.EMBEDDING, user_id)
        await cache_service.set(tenant_id, "key3", "value3", CacheType.SEARCH_RESULT, user_id)
        
        # Invalidate only RESPONSE type
        count = await cache_service.invalidate_type(CacheType.RESPONSE, tenant_id)
        assert count == 1
        
        # Verify only RESPONSE is gone
        assert await cache_service.get(tenant_id, "key1", CacheType.RESPONSE, user_id) is None
        assert await cache_service.get(tenant_id, "key2", CacheType.EMBEDDING, user_id) == "value2"
        assert await cache_service.get(tenant_id, "key3", CacheType.SEARCH_RESULT, user_id) == "value3"
    
    @pytest.mark.asyncio
    async def test_cache_statistics(self, cache_service):
        """Test cache statistics collection."""
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Generate some cache activity
        await cache_service.set(tenant_id, "key1", "value1", CacheType.RESPONSE, user_id)
        await cache_service.set(tenant_id, "key2", "value2", CacheType.EMBEDDING, user_id)
        
        # Generate hits and misses
        await cache_service.get(tenant_id, "key1", CacheType.RESPONSE, user_id)  # hit
        await cache_service.get(tenant_id, "missing", CacheType.RESPONSE, user_id)  # miss
        
        stats = await cache_service.get_stats()
        
        assert stats["total_entries"] == 2
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["hit_rate_percent"] == 50.0
        assert "response" in stats["entries_by_type"]
        assert "embedding" in stats["entries_by_type"]
        assert tenant_id in stats["entries_by_tenant"]
    
    @pytest.mark.asyncio
    async def test_memory_management(self, cache_service):
        """Test memory-based cache eviction."""
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Fill cache beyond memory limit
        large_value = "x" * 1000  # 1KB value
        for i in range(2000):  # Should exceed 1MB limit
            await cache_service.set(tenant_id, f"key{i}", large_value, CacheType.RESPONSE, user_id)
        
        # Trigger memory cleanup
        await cache_service._cleanup_memory()
        
        stats = await cache_service.get_stats()
        assert stats["memory_usage_percent"] <= 80  # Should clean to 80% of limit
    
    @pytest.mark.asyncio
    async def test_cleanup_task(self, cache_service):
        """Test automatic cleanup task."""
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Start cleanup task
        cache_service.start_cleanup_task()
        
        # Set short-lived cache entry
        await cache_service.set(tenant_id, "expire_key", "value", CacheType.RESPONSE, user_id, ttl_seconds=1)
        
        # Wait for cleanup
        await asyncio.sleep(2)
        
        # Should be cleaned up
        value = await cache_service.get(tenant_id, "expire_key", CacheType.RESPONSE, user_id)
        assert value is None
        
        # Stop cleanup task
        await cache_service.stop_cleanup_task()
    
    @pytest.mark.asyncio
    async def test_health_check(self, cache_service):
        """Test cache service health check."""
        health = await cache_service.health_check()
        
        assert health["status"] in ["healthy", "warning", "unhealthy"]
        assert "memory_usage_percent" in health
        assert "total_entries" in health
        assert "hit_rate_percent" in health
        assert "timestamp" in health


class TestCacheMixin:
    """Test cases for CacheMixin and decorators."""
    
    class MockService(CacheMixin):
        """Mock service for testing cache mixin."""
        
        def __init__(self, cache_service):
            super().__init__(cache_service)
            self.call_count = 0
        
        @cached_method(CacheType.RESPONSE, ttl_seconds=300, user_specific=True)
        async def cached_method_test(self, tenant_id: str, user_id: str, param: str):
            """Test method with caching."""
            self.call_count += 1
            return f"result_{param}_{self.call_count}"
        
        @cache_invalidate_on_update([CacheType.RESPONSE], tenant_specific=True)
        async def update_method_test(self, tenant_id: str, param: str):
            """Test method that invalidates cache."""
            return f"updated_{param}"
    
    @pytest.fixture
    def cache_service(self):
        """Create a cache service for testing."""
        return CacheService(max_memory_mb=1, cleanup_interval_seconds=1)
    
    @pytest.fixture
    def mock_service(self, cache_service):
        """Create a mock service with cache mixin."""
        return self.MockService(cache_service)
    
    @pytest.mark.asyncio
    async def test_cached_method_decorator(self, mock_service):
        """Test the @cached_method decorator."""
        tenant_id = "tenant1"
        user_id = "user1"
        param = "test"
        
        # First call should execute method
        result1 = await mock_service.cached_method_test(tenant_id, user_id, param)
        assert result1 == "result_test_1"
        assert mock_service.call_count == 1
        
        # Second call should use cache
        result2 = await mock_service.cached_method_test(tenant_id, user_id, param)
        assert result2 == "result_test_1"  # Same result from cache
        assert mock_service.call_count == 1  # Method not called again
        
        # Different parameters should execute method
        result3 = await mock_service.cached_method_test(tenant_id, user_id, "different")
        assert result3 == "result_different_2"
        assert mock_service.call_count == 2
    
    @pytest.mark.asyncio
    async def test_cache_invalidation_decorator(self, mock_service):
        """Test the @cache_invalidate_on_update decorator."""
        tenant_id = "tenant1"
        user_id = "user1"
        param = "test"
        
        # Cache a result
        result1 = await mock_service.cached_method_test(tenant_id, user_id, param)
        assert result1 == "result_test_1"
        assert mock_service.call_count == 1
        
        # Call update method (should invalidate cache)
        await mock_service.update_method_test(tenant_id, "update")
        
        # Next call should execute method again (cache invalidated)
        result2 = await mock_service.cached_method_test(tenant_id, user_id, param)
        assert result2 == "result_test_2"  # New result
        assert mock_service.call_count == 2  # Method called again
    
    @pytest.mark.asyncio
    async def test_tenant_isolation_in_cached_methods(self, mock_service):
        """Test tenant isolation in cached methods."""
        tenant1 = "tenant1"
        tenant2 = "tenant2"
        user_id = "user1"
        param = "test"
        
        # Cache results for both tenants
        result1 = await mock_service.cached_method_test(tenant1, user_id, param)
        result2 = await mock_service.cached_method_test(tenant2, user_id, param)
        
        assert result1 == "result_test_1"
        assert result2 == "result_test_2"
        assert mock_service.call_count == 2
        
        # Verify both are cached independently
        cached1 = await mock_service.cached_method_test(tenant1, user_id, param)
        cached2 = await mock_service.cached_method_test(tenant2, user_id, param)
        
        assert cached1 == result1
        assert cached2 == result2
        assert mock_service.call_count == 2  # No additional calls


class TestCacheIntegration:
    """Integration tests for cache service with other components."""
    
    @pytest.mark.asyncio
    async def test_cache_key_generation(self):
        """Test cache key generation for tenant isolation."""
        cache_service = CacheService()
        
        # Test user-specific keys
        key1 = cache_service._generate_cache_key("tenant1", "user1", "test", CacheType.RESPONSE)
        key2 = cache_service._generate_cache_key("tenant1", "user2", "test", CacheType.RESPONSE)
        key3 = cache_service._generate_cache_key("tenant2", "user1", "test", CacheType.RESPONSE)
        
        # All keys should be different
        assert key1 != key2
        assert key1 != key3
        assert key2 != key3
        
        # Keys should contain tenant and user info
        assert "tenant1" in key1
        assert "user1" in key1
        assert "response" in key1
        
        # Test tenant-wide keys
        key4 = cache_service._generate_cache_key("tenant1", None, "test", CacheType.PRODUCT_DATA)
        key5 = cache_service._generate_cache_key("tenant2", None, "test", CacheType.PRODUCT_DATA)
        
        assert key4 != key5
        assert "tenant1" in key4
        assert "user" not in key4  # No user in tenant-wide key
        
        await cache_service.stop_cleanup_task()
    
    @pytest.mark.asyncio
    async def test_concurrent_cache_operations(self):
        """Test concurrent cache operations for thread safety."""
        cache_service = CacheService()
        
        async def cache_worker(tenant_id: str, user_id: str, worker_id: int):
            """Worker function for concurrent testing."""
            for i in range(10):
                key = f"key_{worker_id}_{i}"
                value = f"value_{worker_id}_{i}"
                
                # Set and get
                await cache_service.set(tenant_id, key, value, CacheType.RESPONSE, user_id)
                cached = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
                assert cached == value
        
        # Run multiple workers concurrently
        tasks = []
        for i in range(5):
            task = cache_worker(f"tenant{i % 2}", f"user{i}", i)
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        
        # Verify final state
        stats = await cache_service.get_stats()
        assert stats["total_entries"] == 50  # 5 workers * 10 keys each
        
        await cache_service.stop_cleanup_task()
    
    @pytest.mark.asyncio
    async def test_cache_size_calculation(self):
        """Test cache size calculation for different data types."""
        cache_service = CacheService()
        
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Test different data types
        test_data = [
            ("string", "hello world"),
            ("int", 12345),
            ("float", 123.45),
            ("list", [1, 2, 3, "test"]),
            ("dict", {"key": "value", "number": 42}),
            ("bytes", b"binary data")
        ]
        
        for data_type, value in test_data:
            await cache_service.set(tenant_id, f"key_{data_type}", value, CacheType.RESPONSE, user_id)
        
        stats = await cache_service.get_stats()
        assert stats["total_entries"] == len(test_data)
        assert stats["total_size_bytes"] > 0
        
        await cache_service.stop_cleanup_task()


if __name__ == "__main__":
    pytest.main([__file__])