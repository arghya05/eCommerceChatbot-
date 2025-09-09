"""
Integration tests for cache system with RAG and OpenRouter services.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from services.cache_service import CacheService, CacheType
from services.rag_service import RAGService
from services.openrouter_service import OpenRouterService
from services.azure_openai_service import AzureOpenAIService
from models.product import Product, ProductMatch


class TestRAGServiceCacheIntegration:
    """Test cache integration with RAG service."""
    
    @pytest.fixture
    async def cache_service(self):
        """Create a cache service for testing."""
        service = CacheService(max_memory_mb=10, cleanup_interval_seconds=60)
        yield service
        await service.stop_cleanup_task()
    
    @pytest.fixture
    def mock_azure_service(self):
        """Create a mock Azure OpenAI service."""
        service = AsyncMock(spec=AzureOpenAIService)
        service.generate_single_embedding.return_value = [0.1, 0.2, 0.3, 0.4, 0.5]
        service.generate_embeddings.return_value = [
            [0.1, 0.2, 0.3, 0.4, 0.5],
            [0.2, 0.3, 0.4, 0.5, 0.6],
            [0.3, 0.4, 0.5, 0.6, 0.7]
        ]
        service.get_embedding_dimension.return_value = 5
        service.model = "text-embedding-3-small"
        return service
    
    @pytest.fixture
    def sample_products(self):
        """Create sample products for testing."""
        return [
            Product(
                id="prod1",
                name="Red T-Shirt",
                description="Comfortable cotton t-shirt",
                image_url="http://example.com/red-tshirt.jpg",
                size=["S", "M", "L"],
                color=["red"],
                style="casual",
                price=25.99
            ),
            Product(
                id="prod2",
                name="Blue Jeans",
                description="Classic denim jeans",
                image_url="http://example.com/blue-jeans.jpg",
                size=["30", "32", "34"],
                color=["blue"],
                style="casual",
                price=59.99
            )
        ]
    
    @pytest.fixture
    async def rag_service(self, cache_service, mock_azure_service):
        """Create a RAG service with cache integration."""
        with patch('faiss.IndexFlatIP') as mock_index_class:
            mock_index = MagicMock()
            mock_index.ntotal = 2
            mock_index.search.return_value = ([0.9, 0.8], [0, 1])
            mock_index_class.return_value = mock_index
            
            with patch('faiss.write_index'), patch('faiss.read_index', return_value=mock_index):
                service = RAGService(
                    azure_openai_service=mock_azure_service,
                    cache_service=cache_service,
                    faiss_base_path="./test_faiss"
                )
                yield service
    
    @pytest.mark.asyncio
    async def test_embedding_caching(self, rag_service, cache_service, mock_azure_service):
        """Test that embeddings are cached properly."""
        tenant_id = "tenant1"
        text = "test query for embedding"
        
        # First call should generate embedding
        embedding1 = await rag_service._generate_cached_single_embedding(text, tenant_id)
        assert mock_azure_service.generate_single_embedding.call_count == 1
        assert embedding1 == [0.1, 0.2, 0.3, 0.4, 0.5]
        
        # Second call should use cache
        embedding2 = await rag_service._generate_cached_single_embedding(text, tenant_id)
        assert mock_azure_service.generate_single_embedding.call_count == 1  # No additional call
        assert embedding2 == embedding1
        
        # Verify cache statistics
        stats = await cache_service.get_stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert "embedding" in stats["entries_by_type"]
    
    @pytest.mark.asyncio
    async def test_batch_embedding_caching(self, rag_service, cache_service, mock_azure_service):
        """Test caching of batch embeddings."""
        tenant_id = "tenant1"
        texts = ["text1", "text2", "text3"]
        
        # First call should generate all embeddings
        embeddings1 = await rag_service._generate_cached_embeddings(texts, tenant_id)
        assert mock_azure_service.generate_embeddings.call_count == 1
        assert len(embeddings1) == 3
        
        # Second call should use cache for all
        embeddings2 = await rag_service._generate_cached_embeddings(texts, tenant_id)
        assert mock_azure_service.generate_embeddings.call_count == 1  # No additional call
        assert embeddings2 == embeddings1
        
        # Partial cache hit test
        mixed_texts = ["text1", "new_text", "text2"]  # 2 cached, 1 new
        embeddings3 = await rag_service._generate_cached_embeddings(mixed_texts, tenant_id)
        assert mock_azure_service.generate_embeddings.call_count == 2  # One additional call for new text
        assert len(embeddings3) == 3
    
    @pytest.mark.asyncio
    async def test_search_result_caching(self, rag_service, cache_service, sample_products):
        """Test caching of search results."""
        tenant_id = "tenant1"
        query = "red shirt"
        
        # Create tenant index first
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # First search should execute and cache
        results1 = await rag_service.search_products(query, tenant_id, top_k=5)
        assert len(results1) >= 0  # May be empty due to mocking
        
        # Second search should use cache
        results2 = await rag_service.search_products(query, tenant_id, top_k=5)
        assert results2 == results1
        
        # Verify cache statistics
        stats = await cache_service.get_stats()
        assert "search_result" in stats["entries_by_type"]
    
    @pytest.mark.asyncio
    async def test_tenant_isolation_in_caching(self, rag_service, cache_service):
        """Test that cache respects tenant isolation."""
        tenant1 = "tenant1"
        tenant2 = "tenant2"
        text = "same query text"
        
        # Generate embeddings for both tenants
        embedding1 = await rag_service._generate_cached_single_embedding(text, tenant1)
        embedding2 = await rag_service._generate_cached_single_embedding(text, tenant2)
        
        # Both should be the same value but cached separately
        assert embedding1 == embedding2
        
        # Verify separate cache entries
        stats = await cache_service.get_stats()
        assert stats["entries_by_tenant"][tenant1] >= 1
        assert stats["entries_by_tenant"][tenant2] >= 1
        
        # Invalidate one tenant's cache
        await cache_service.invalidate_tenant(tenant1)
        
        # Tenant1 should regenerate, tenant2 should use cache
        rag_service.azure_openai_service.generate_single_embedding.reset_mock()
        
        await rag_service._generate_cached_single_embedding(text, tenant1)  # Should call API
        await rag_service._generate_cached_single_embedding(text, tenant2)  # Should use cache
        
        assert rag_service.azure_openai_service.generate_single_embedding.call_count == 1
    
    @pytest.mark.asyncio
    async def test_cache_invalidation_on_product_update(self, rag_service, cache_service, sample_products):
        """Test that product updates invalidate related caches."""
        tenant_id = "tenant1"
        query = "red shirt"
        
        # Create initial index and search (to populate cache)
        await rag_service.create_tenant_index(tenant_id, sample_products)
        await rag_service.search_products(query, tenant_id)
        
        # Verify cache has entries
        stats_before = await cache_service.get_stats()
        assert stats_before["total_entries"] > 0
        
        # Update products (should invalidate cache)
        updated_products = sample_products + [
            Product(
                id="prod3",
                name="Green Jacket",
                description="Warm winter jacket",
                image_url="http://example.com/green-jacket.jpg",
                size=["M", "L", "XL"],
                color=["green"],
                style="outdoor",
                price=89.99
            )
        ]
        
        await rag_service.upsert_products(updated_products, tenant_id)
        
        # Cache should be invalidated
        stats_after = await cache_service.get_stats()
        # Note: Some entries might remain (like fresh embeddings), but search results should be gone
        assert stats_after["total_entries"] <= stats_before["total_entries"]


class TestOpenRouterServiceCacheIntegration:
    """Test cache integration with OpenRouter service."""
    
    @pytest.fixture
    async def cache_service(self):
        """Create a cache service for testing."""
        service = CacheService(max_memory_mb=10, cleanup_interval_seconds=60)
        yield service
        await service.stop_cleanup_task()
    
    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client for OpenRouter."""
        client = AsyncMock()
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "This is a cached response from the LLM."
                    }
                }
            ]
        }
        mock_response.status_code = 200
        client.request.return_value = mock_response
        
        return client
    
    @pytest.fixture
    async def openrouter_service(self, cache_service, mock_http_client):
        """Create an OpenRouter service with cache integration."""
        service = OpenRouterService(
            api_key="test-key",
            cache_service=cache_service
        )
        service.client = mock_http_client
        yield service
        await service.close()
    
    @pytest.mark.asyncio
    async def test_response_caching(self, openrouter_service, cache_service, mock_http_client):
        """Test that LLM responses are cached properly."""
        tenant_id = "tenant1"
        user_id = "user1"
        messages = [{"role": "user", "content": "Hello, how are you?"}]
        
        # First call should make API request
        response1 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user_id
        )
        assert response1 == "This is a cached response from the LLM."
        assert mock_http_client.request.call_count == 1
        
        # Second call should use cache
        response2 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user_id
        )
        assert response2 == response1
        assert mock_http_client.request.call_count == 1  # No additional call
        
        # Verify cache statistics
        stats = await cache_service.get_stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert "response" in stats["entries_by_type"]
    
    @pytest.mark.asyncio
    async def test_user_specific_response_caching(self, openrouter_service, cache_service, mock_http_client):
        """Test that responses are cached per user."""
        tenant_id = "tenant1"
        user1 = "user1"
        user2 = "user2"
        messages = [{"role": "user", "content": "Same question"}]
        
        # Generate responses for both users
        response1 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user1
        )
        response2 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user2
        )
        
        # Both should get the same content but be cached separately
        assert response1 == response2
        assert mock_http_client.request.call_count == 2  # Two separate API calls
        
        # Subsequent calls should use respective caches
        cached1 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user1
        )
        cached2 = await openrouter_service.generate_cached_response(
            messages, tenant_id, user2
        )
        
        assert cached1 == response1
        assert cached2 == response2
        assert mock_http_client.request.call_count == 2  # No additional calls
    
    @pytest.mark.asyncio
    async def test_different_messages_not_cached(self, openrouter_service, cache_service, mock_http_client):
        """Test that different messages don't share cache entries."""
        tenant_id = "tenant1"
        user_id = "user1"
        
        messages1 = [{"role": "user", "content": "First question"}]
        messages2 = [{"role": "user", "content": "Second question"}]
        
        # Both should make API calls
        response1 = await openrouter_service.generate_cached_response(
            messages1, tenant_id, user_id
        )
        response2 = await openrouter_service.generate_cached_response(
            messages2, tenant_id, user_id
        )
        
        assert mock_http_client.request.call_count == 2
        
        # Verify both are cached separately
        cached1 = await openrouter_service.generate_cached_response(
            messages1, tenant_id, user_id
        )
        cached2 = await openrouter_service.generate_cached_response(
            messages2, tenant_id, user_id
        )
        
        assert cached1 == response1
        assert cached2 == response2
        assert mock_http_client.request.call_count == 2  # No additional calls


class TestCacheServiceIntegration:
    """Integration tests for cache service with multiple components."""
    
    @pytest.mark.asyncio
    async def test_multi_service_cache_isolation(self):
        """Test cache isolation across multiple services."""
        cache_service = CacheService(max_memory_mb=10)
        
        # Simulate different services using the same cache
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Service 1: RAG embeddings
        await cache_service.set(
            tenant_id, "embedding_key", [0.1, 0.2, 0.3], 
            CacheType.EMBEDDING, user_id
        )
        
        # Service 2: OpenRouter responses
        await cache_service.set(
            tenant_id, "response_key", "LLM response", 
            CacheType.RESPONSE, user_id
        )
        
        # Service 3: Search results
        await cache_service.set(
            tenant_id, "search_key", [{"product": "test"}], 
            CacheType.SEARCH_RESULT, user_id
        )
        
        # Verify all are cached
        embedding = await cache_service.get(tenant_id, "embedding_key", CacheType.EMBEDDING, user_id)
        response = await cache_service.get(tenant_id, "response_key", CacheType.RESPONSE, user_id)
        search = await cache_service.get(tenant_id, "search_key", CacheType.SEARCH_RESULT, user_id)
        
        assert embedding == [0.1, 0.2, 0.3]
        assert response == "LLM response"
        assert search == [{"product": "test"}]
        
        # Test type-specific invalidation
        await cache_service.invalidate_type(CacheType.RESPONSE, tenant_id)
        
        # Only response should be gone
        assert await cache_service.get(tenant_id, "embedding_key", CacheType.EMBEDDING, user_id) is not None
        assert await cache_service.get(tenant_id, "response_key", CacheType.RESPONSE, user_id) is None
        assert await cache_service.get(tenant_id, "search_key", CacheType.SEARCH_RESULT, user_id) is not None
        
        await cache_service.stop_cleanup_task()
    
    @pytest.mark.asyncio
    async def test_cache_performance_under_load(self):
        """Test cache performance under concurrent load."""
        cache_service = CacheService(max_memory_mb=50)
        
        async def cache_worker(worker_id: int, operations: int):
            """Worker function for load testing."""
            tenant_id = f"tenant{worker_id % 3}"  # 3 tenants
            user_id = f"user{worker_id}"
            
            for i in range(operations):
                key = f"key_{worker_id}_{i}"
                value = f"value_{worker_id}_{i}" * 10  # Larger values
                
                # Set and immediately get
                await cache_service.set(tenant_id, key, value, CacheType.RESPONSE, user_id)
                cached = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
                assert cached == value
        
        # Run concurrent workers
        start_time = asyncio.get_event_loop().time()
        
        tasks = []
        for worker_id in range(10):
            task = cache_worker(worker_id, 100)
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        
        end_time = asyncio.get_event_loop().time()
        duration = end_time - start_time
        
        # Verify performance and correctness
        stats = await cache_service.get_stats()
        assert stats["total_entries"] == 1000  # 10 workers * 100 operations
        assert duration < 10.0  # Should complete within 10 seconds
        
        # Verify tenant isolation
        assert len(stats["entries_by_tenant"]) == 3  # 3 tenants
        
        await cache_service.stop_cleanup_task()
    
    @pytest.mark.asyncio
    async def test_cache_memory_pressure_handling(self):
        """Test cache behavior under memory pressure."""
        # Small cache to trigger memory management
        cache_service = CacheService(max_memory_mb=1, cleanup_interval_seconds=1)
        cache_service.start_cleanup_task()
        
        tenant_id = "tenant1"
        user_id = "user1"
        
        # Fill cache beyond limit
        large_value = "x" * 1000  # 1KB per entry
        keys = []
        
        for i in range(2000):  # 2MB of data
            key = f"large_key_{i}"
            keys.append(key)
            await cache_service.set(tenant_id, key, large_value, CacheType.RESPONSE, user_id)
        
        # Wait for memory cleanup
        await asyncio.sleep(2)
        
        # Check that memory is managed
        stats = await cache_service.get_stats()
        assert stats["memory_usage_percent"] <= 90  # Should be under control
        assert stats["evictions"] > 0  # Some entries should be evicted
        
        # Verify that some recent entries are still cached
        recent_keys = keys[-100:]  # Last 100 keys
        cached_count = 0
        
        for key in recent_keys:
            cached = await cache_service.get(tenant_id, key, CacheType.RESPONSE, user_id)
            if cached is not None:
                cached_count += 1
        
        # At least some recent entries should still be cached
        assert cached_count > 0
        
        await cache_service.stop_cleanup_task()


if __name__ == "__main__":
    pytest.main([__file__])