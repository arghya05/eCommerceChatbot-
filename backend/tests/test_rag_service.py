"""
Unit tests for RAG service with tenant-isolated FAISS indexes.
"""

import asyncio
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import numpy as np
import faiss

from backend.services.rag_service import (
    RAGService,
    FAISSIndexMetadata,
    RAGServiceError,
    TenantIndexNotFoundError,
    IndexCorruptionError
)
from backend.services.azure_openai_service import AzureOpenAIService
from backend.models.product import Product, ProductMatch


@pytest.fixture
def sample_products():
    """Sample products for testing."""
    return [
        Product(
            id="prod_1",
            name="Red Evening Dress",
            description="Elegant red dress for special occasions",
            image_url="https://example.com/red-dress.jpg",
            size=["S", "M", "L"],
            color=["Red"],
            style="Evening",
            price=299.99
        ),
        Product(
            id="prod_2",
            name="Blue Casual Shirt",
            description="Comfortable blue shirt for everyday wear",
            image_url="https://example.com/blue-shirt.jpg",
            size=["M", "L", "XL"],
            color=["Blue"],
            style="Casual",
            price=49.99
        ),
        Product(
            id="prod_3",
            name="Black Formal Suit",
            description="Professional black suit for business meetings",
            image_url="https://example.com/black-suit.jpg",
            size=["M", "L", "XL", "XXL"],
            color=["Black"],
            style="Formal",
            price=599.99
        )
    ]


@pytest.fixture
def mock_azure_openai_service():
    """Mock Azure OpenAI service."""
    service = AsyncMock(spec=AzureOpenAIService)
    service.model = "text-embedding-3-small"
    service.get_embedding_dimension.return_value = 1536
    
    # Mock embeddings - return embeddings based on input length
    def mock_generate_embeddings(texts):
        return [[0.1 + i * 0.1] * 1536 for i in range(len(texts))]
    
    service.generate_embeddings.side_effect = mock_generate_embeddings
    service.generate_single_embedding.return_value = [0.15] * 1536  # Query embedding
    
    return service


@pytest.fixture
def temp_faiss_dir():
    """Temporary directory for FAISS indexes."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield temp_dir


@pytest.fixture
def rag_service(mock_azure_openai_service, temp_faiss_dir):
    """RAG service instance for testing."""
    service = RAGService(
        azure_openai_service=mock_azure_openai_service,
        faiss_base_path=temp_faiss_dir,
        max_cached_indexes=5
    )
    return service


class TestRAGService:
    """Test cases for RAG service."""
    
    @pytest.mark.asyncio
    async def test_initialization(self, mock_azure_openai_service, temp_faiss_dir):
        """Test RAG service initialization."""
        service = RAGService(
            azure_openai_service=mock_azure_openai_service,
            faiss_base_path=temp_faiss_dir
        )
        
        assert service.azure_openai_service == mock_azure_openai_service
        assert service.faiss_base_path == Path(temp_faiss_dir)
        assert service.max_cached_indexes == 10  # default value
        assert len(service.faiss_indexes) == 0
        assert len(service.index_metadata) == 0
        assert len(service.index_locks) == 0
        
        # Check that base directory was created
        assert Path(temp_faiss_dir).exists()
    
    @pytest.mark.asyncio
    async def test_create_tenant_index_with_products(self, rag_service, sample_products):
        """Test creating a tenant index with products."""
        tenant_id = "tenant_123"
        
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Check that files were created
        index_path = rag_service._get_index_path(tenant_id)
        metadata_path = rag_service._get_metadata_path(tenant_id)
        
        assert index_path.exists()
        assert metadata_path.exists()
        
        # Check that index is cached
        assert tenant_id in rag_service.faiss_indexes
        assert tenant_id in rag_service.index_metadata
        
        # Verify metadata
        metadata = rag_service.index_metadata[tenant_id]
        assert metadata.tenant_id == tenant_id
        assert metadata.index_size == len(sample_products)
        assert metadata.embedding_model == "text-embedding-3-small"
        assert metadata.embedding_dimension == 1536
        assert len(metadata.product_id_mapping) == len(sample_products)
        assert len(metadata.products_metadata) == len(sample_products)
        
        # Verify FAISS index
        index = rag_service.faiss_indexes[tenant_id]
        assert index.ntotal == len(sample_products)
        assert index.d == 1536
    
    @pytest.mark.asyncio
    async def test_create_empty_tenant_index(self, rag_service):
        """Test creating an empty tenant index."""
        tenant_id = "empty_tenant"
        
        await rag_service.create_tenant_index(tenant_id, [])
        
        # Check that files were created
        index_path = rag_service._get_index_path(tenant_id)
        metadata_path = rag_service._get_metadata_path(tenant_id)
        
        assert index_path.exists()
        assert metadata_path.exists()
        
        # Verify metadata
        metadata = rag_service.index_metadata[tenant_id]
        assert metadata.index_size == 0
        assert len(metadata.product_id_mapping) == 0
        assert len(metadata.products_metadata) == 0
        
        # Verify FAISS index
        index = rag_service.faiss_indexes[tenant_id]
        assert index.ntotal == 0
    
    @pytest.mark.asyncio
    async def test_get_tenant_index_cached(self, rag_service, sample_products):
        """Test getting a cached tenant index."""
        tenant_id = "cached_tenant"
        
        # Create index first
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Get index (should be from cache)
        index, metadata = await rag_service.get_tenant_index(tenant_id)
        
        assert index is rag_service.faiss_indexes[tenant_id]
        assert metadata is rag_service.index_metadata[tenant_id]
        assert metadata.tenant_id == tenant_id
        assert metadata.index_size == len(sample_products)
    
    @pytest.mark.asyncio
    async def test_get_tenant_index_from_disk(self, rag_service, sample_products):
        """Test loading a tenant index from disk."""
        tenant_id = "disk_tenant"
        
        # Create index first
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Clear cache
        await rag_service.cleanup_cache()
        assert tenant_id not in rag_service.faiss_indexes
        
        # Get index (should load from disk)
        index, metadata = await rag_service.get_tenant_index(tenant_id)
        
        assert tenant_id in rag_service.faiss_indexes
        assert tenant_id in rag_service.index_metadata
        assert metadata.tenant_id == tenant_id
        assert metadata.index_size == len(sample_products)
        assert index.ntotal == len(sample_products)
    
    @pytest.mark.asyncio
    async def test_get_nonexistent_tenant_index(self, rag_service):
        """Test getting a non-existent tenant index."""
        with pytest.raises(TenantIndexNotFoundError):
            await rag_service.get_tenant_index("nonexistent_tenant")
    
    @pytest.mark.asyncio
    async def test_search_products(self, rag_service, sample_products):
        """Test searching for products."""
        tenant_id = "search_tenant"
        
        # Create index
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Search for products
        matches = await rag_service.search_products("red dress", tenant_id, top_k=5)
        
        assert len(matches) <= 5
        assert all(isinstance(match, ProductMatch) for match in matches)
        
        # Verify results are sorted by score (descending)
        scores = [match.score for match in matches]
        assert scores == sorted(scores, reverse=True)
        
        # Verify product data
        for match in matches:
            assert match.product.id in ["prod_1", "prod_2", "prod_3"]
            assert match.score >= 0.0
            assert match.reasoning is not None
    
    @pytest.mark.asyncio
    async def test_search_empty_index(self, rag_service):
        """Test searching an empty index."""
        tenant_id = "empty_search_tenant"
        
        # Create empty index
        await rag_service.create_tenant_index(tenant_id, [])
        
        # Search should return empty results
        matches = await rag_service.search_products("any query", tenant_id)
        assert len(matches) == 0
    
    @pytest.mark.asyncio
    async def test_search_nonexistent_tenant(self, rag_service):
        """Test searching for a non-existent tenant."""
        with pytest.raises(TenantIndexNotFoundError):
            await rag_service.search_products("query", "nonexistent_tenant")
    
    @pytest.mark.asyncio
    async def test_search_with_min_score(self, rag_service, sample_products):
        """Test searching with minimum score threshold."""
        tenant_id = "min_score_tenant"
        
        # Create index
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Search with high minimum score (should return fewer results)
        matches = await rag_service.search_products(
            "red dress", tenant_id, top_k=10, min_score=0.9
        )
        
        # All returned matches should have score >= min_score
        for match in matches:
            assert match.score >= 0.9
    
    @pytest.mark.asyncio
    async def test_upsert_products(self, rag_service, sample_products):
        """Test upserting products."""
        tenant_id = "upsert_tenant"
        
        # Initial creation
        await rag_service.create_tenant_index(tenant_id, sample_products[:2])
        
        # Verify initial state
        metadata = rag_service.index_metadata[tenant_id]
        assert metadata.index_size == 2
        
        # Upsert with all products (should rebuild)
        await rag_service.upsert_products(sample_products, tenant_id)
        
        # Verify updated state
        metadata = rag_service.index_metadata[tenant_id]
        assert metadata.index_size == len(sample_products)
        
        index = rag_service.faiss_indexes[tenant_id]
        assert index.ntotal == len(sample_products)
    
    @pytest.mark.asyncio
    async def test_delete_tenant_index(self, rag_service, sample_products):
        """Test deleting a tenant index."""
        tenant_id = "delete_tenant"
        
        # Create index
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Verify it exists
        assert tenant_id in rag_service.faiss_indexes
        assert rag_service._get_index_path(tenant_id).exists()
        assert rag_service._get_metadata_path(tenant_id).exists()
        
        # Delete index
        deleted = await rag_service.delete_tenant_index(tenant_id)
        assert deleted is True
        
        # Verify it's gone
        assert tenant_id not in rag_service.faiss_indexes
        assert tenant_id not in rag_service.index_metadata
        assert not rag_service._get_index_path(tenant_id).exists()
        assert not rag_service._get_metadata_path(tenant_id).exists()
    
    @pytest.mark.asyncio
    async def test_delete_nonexistent_tenant_index(self, rag_service):
        """Test deleting a non-existent tenant index."""
        deleted = await rag_service.delete_tenant_index("nonexistent_tenant")
        assert deleted is False
    
    @pytest.mark.asyncio
    async def test_get_tenant_stats(self, rag_service, sample_products):
        """Test getting tenant statistics."""
        tenant_id = "stats_tenant"
        
        # Create index
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Get stats
        stats = await rag_service.get_tenant_stats(tenant_id)
        
        assert stats["tenant_id"] == tenant_id
        assert stats["index_size"] == len(sample_products)
        assert stats["embedding_dimension"] == 1536
        assert stats["embedding_model"] == "text-embedding-3-small"
        assert stats["index_file_exists"] is True
        assert stats["metadata_file_exists"] is True
        assert stats["cached_in_memory"] is True
        assert "last_updated" in stats
    
    @pytest.mark.asyncio
    async def test_get_stats_nonexistent_tenant(self, rag_service):
        """Test getting stats for non-existent tenant."""
        stats = await rag_service.get_tenant_stats("nonexistent_tenant")
        
        assert stats["tenant_id"] == "nonexistent_tenant"
        assert stats["index_size"] == 0
        assert stats["exists"] is False
        assert stats["cached_in_memory"] is False
    
    @pytest.mark.asyncio
    async def test_list_tenant_indexes(self, rag_service, sample_products):
        """Test listing tenant indexes."""
        # Initially empty
        tenants = await rag_service.list_tenant_indexes()
        assert len(tenants) == 0
        
        # Create some indexes
        await rag_service.create_tenant_index("tenant_a", sample_products)
        await rag_service.create_tenant_index("tenant_b", sample_products[:1])
        
        # List should return both tenants
        tenants = await rag_service.list_tenant_indexes()
        assert len(tenants) == 2
        assert "tenant_a" in tenants
        assert "tenant_b" in tenants
        assert tenants == sorted(tenants)  # Should be sorted
    
    @pytest.mark.asyncio
    async def test_cache_management(self, rag_service, sample_products):
        """Test index cache management."""
        # Set low cache limit
        rag_service.max_cached_indexes = 2
        
        # Create more indexes than cache limit
        for i in range(3):
            tenant_id = f"cache_tenant_{i}"
            await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Cache should be limited
        assert len(rag_service.faiss_indexes) <= rag_service.max_cached_indexes
    
    @pytest.mark.asyncio
    async def test_cleanup_cache(self, rag_service, sample_products):
        """Test cache cleanup."""
        # Create some indexes
        await rag_service.create_tenant_index("tenant_1", sample_products)
        await rag_service.create_tenant_index("tenant_2", sample_products)
        
        assert len(rag_service.faiss_indexes) == 2
        assert len(rag_service.index_metadata) == 2
        
        # Cleanup cache
        count = await rag_service.cleanup_cache()
        
        assert count == 2
        assert len(rag_service.faiss_indexes) == 0
        assert len(rag_service.index_metadata) == 0
    
    @pytest.mark.asyncio
    async def test_health_check(self, rag_service, sample_products):
        """Test health check."""
        # Create an index
        await rag_service.create_tenant_index("health_tenant", sample_products)
        
        # Mock Azure OpenAI health check
        rag_service.azure_openai_service.health_check.return_value = {
            "status": "healthy"
        }
        
        health = await rag_service.health_check()
        
        assert health["status"] == "healthy"
        assert "faiss_base_path" in health
        assert health["tenant_count"] == 1
        assert health["cached_indexes"] == 1
        assert health["azure_openai_status"] == "healthy"
        assert "timestamp" in health


class TestTenantIsolation:
    """Test cases for tenant isolation."""
    
    @pytest.mark.asyncio
    async def test_tenant_isolation_separate_indexes(self, rag_service, sample_products):
        """Test that tenants have completely separate indexes."""
        tenant_a = "tenant_a"
        tenant_b = "tenant_b"
        
        # Create indexes for both tenants
        await rag_service.create_tenant_index(tenant_a, sample_products[:2])
        await rag_service.create_tenant_index(tenant_b, sample_products[1:])
        
        # Verify separate file paths
        path_a = rag_service._get_index_path(tenant_a)
        path_b = rag_service._get_index_path(tenant_b)
        assert path_a != path_b
        assert path_a.exists()
        assert path_b.exists()
        
        # Verify separate in-memory indexes
        index_a = rag_service.faiss_indexes[tenant_a]
        index_b = rag_service.faiss_indexes[tenant_b]
        assert index_a is not index_b
        
        # Verify separate metadata
        metadata_a = rag_service.index_metadata[tenant_a]
        metadata_b = rag_service.index_metadata[tenant_b]
        assert metadata_a is not metadata_b
        assert metadata_a.tenant_id != metadata_b.tenant_id
    
    @pytest.mark.asyncio
    async def test_tenant_search_isolation(self, rag_service, sample_products):
        """Test that tenant searches are completely isolated."""
        tenant_a = "tenant_a"
        tenant_b = "tenant_b"
        
        # Create different product sets for each tenant
        products_a = [sample_products[0]]  # Only red dress
        products_b = [sample_products[1]]  # Only blue shirt
        
        await rag_service.create_tenant_index(tenant_a, products_a)
        await rag_service.create_tenant_index(tenant_b, products_b)
        
        # Search tenant A - should only find red dress
        matches_a = await rag_service.search_products("dress", tenant_a)
        product_ids_a = {match.product.id for match in matches_a}
        assert "prod_1" in product_ids_a  # red dress
        assert "prod_2" not in product_ids_a  # blue shirt should not be found
        
        # Search tenant B - should only find blue shirt
        matches_b = await rag_service.search_products("shirt", tenant_b)
        product_ids_b = {match.product.id for match in matches_b}
        assert "prod_2" in product_ids_b  # blue shirt
        assert "prod_1" not in product_ids_b  # red dress should not be found
    
    @pytest.mark.asyncio
    async def test_validate_tenant_isolation(self, rag_service, sample_products):
        """Test tenant isolation validation."""
        tenant_a = "isolation_tenant_a"
        tenant_b = "isolation_tenant_b"
        
        # Create indexes with different products
        await rag_service.create_tenant_index(tenant_a, [sample_products[0]])
        await rag_service.create_tenant_index(tenant_b, [sample_products[1]])
        
        # Validate isolation
        validation = await rag_service.validate_tenant_isolation(tenant_a, tenant_b)
        
        assert validation["tenant_a"] == tenant_a
        assert validation["tenant_b"] == tenant_b
        assert validation["isolated"] is True
        assert len(validation["issues"]) == 0
    
    @pytest.mark.asyncio
    async def test_concurrent_tenant_operations(self, rag_service, sample_products):
        """Test concurrent operations on different tenants."""
        async def create_and_search(tenant_id: str, products: list):
            await rag_service.create_tenant_index(tenant_id, products)
            matches = await rag_service.search_products("test query", tenant_id)
            return len(matches)
        
        # Run concurrent operations for different tenants
        tasks = [
            create_and_search(f"concurrent_tenant_{i}", sample_products)
            for i in range(3)
        ]
        
        results = await asyncio.gather(*tasks)
        
        # All operations should succeed
        assert all(isinstance(result, int) for result in results)
        
        # Verify all tenants have separate indexes
        for i in range(3):
            tenant_id = f"concurrent_tenant_{i}"
            assert tenant_id in rag_service.faiss_indexes
            assert rag_service._get_index_path(tenant_id).exists()


class TestErrorHandling:
    """Test cases for error handling."""
    
    @pytest.mark.asyncio
    async def test_azure_openai_service_failure(self, temp_faiss_dir, sample_products):
        """Test handling of Azure OpenAI service failures."""
        # Mock service that fails
        mock_service = AsyncMock(spec=AzureOpenAIService)
        mock_service.model = "test-model"
        mock_service.get_embedding_dimension.return_value = 1536
        from backend.services.azure_openai_service import AzureOpenAIError
        mock_service.generate_embeddings.side_effect = AzureOpenAIError("API failure")
        
        rag_service = RAGService(
            azure_openai_service=mock_service,
            faiss_base_path=temp_faiss_dir
        )
        
        # Should raise RAGServiceError
        with pytest.raises(RAGServiceError, match="Embedding generation failed"):
            await rag_service.create_tenant_index("test_tenant", sample_products)
    
    @pytest.mark.asyncio
    async def test_corrupted_metadata_file(self, rag_service, sample_products):
        """Test handling of corrupted metadata files."""
        tenant_id = "corrupted_tenant"
        
        # Create index normally
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Corrupt the metadata file
        metadata_path = rag_service._get_metadata_path(tenant_id)
        with open(metadata_path, 'w') as f:
            f.write("invalid json content")
        
        # Clear cache to force reload from disk
        await rag_service.cleanup_cache()
        
        # Should raise IndexCorruptionError
        with pytest.raises(IndexCorruptionError):
            await rag_service.get_tenant_index(tenant_id)
    
    @pytest.mark.asyncio
    async def test_missing_metadata_file(self, rag_service, sample_products):
        """Test handling of missing metadata files."""
        tenant_id = "missing_metadata_tenant"
        
        # Create index normally
        await rag_service.create_tenant_index(tenant_id, sample_products)
        
        # Remove metadata file
        metadata_path = rag_service._get_metadata_path(tenant_id)
        metadata_path.unlink()
        
        # Clear cache to force reload from disk
        await rag_service.cleanup_cache()
        
        # Should raise IndexCorruptionError
        with pytest.raises(IndexCorruptionError):
            await rag_service.get_tenant_index(tenant_id)
    
    @pytest.mark.asyncio
    async def test_permission_error_handling(self, rag_service, sample_products):
        """Test handling of file permission errors."""
        tenant_id = "permission_tenant"
        
        # Mock Path.mkdir to raise PermissionError
        with patch.object(Path, 'mkdir', side_effect=PermissionError("Permission denied")):
            # Should handle gracefully during initialization
            pass  # RAGService init should still work as base path creation is optional
        
        # Test write permission error during index creation
        with patch('faiss.write_index', side_effect=PermissionError("Permission denied")):
            with pytest.raises(RAGServiceError):
                await rag_service.create_tenant_index(tenant_id, sample_products)


if __name__ == "__main__":
    pytest.main([__file__])