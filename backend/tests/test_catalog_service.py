import pytest
import json
from pathlib import Path
from unittest.mock import Mock, AsyncMock
from backend.catalog.catalog_service import CatalogService, SearchRankingConfig
from backend.models.product import Product, ProductMatch
from backend.services.rag_service import TenantIndexNotFoundError
from backend.catalog.catalog_service import CatalogLoadError


class TestCatalogService:
    """Test catalog service functionality."""
    
    @pytest.fixture
    def mock_rag_service(self):
        """Create mock RAG service."""
        mock = Mock()
        mock.search_products = AsyncMock()
        mock.create_tenant_index = AsyncMock()
        mock.get_tenant_stats = Mock()
        return mock
    
    @pytest.fixture
    def catalog_service(self, mock_rag_service, tmp_path):
        """Create catalog service with mocked dependencies."""
        service = CatalogService(
            rag_service=mock_rag_service,
            catalog_base_path=str(tmp_path)
        )
        return service
    
    @pytest.fixture
    def sample_products(self):
        """Create sample products for testing."""
        return [
            Product(
                id="test_001",
                name="Red Evening Dress",
                description="Elegant red evening dress perfect for special occasions",
                image_url="https://example.com/red-dress.jpg",
                size=["S", "M", "L"],
                color=["Red"],
                style="Evening",
                price=199.99
            ),
            Product(
                id="test_002",
                name="Blue Casual Shirt",
                description="Comfortable blue casual shirt for everyday wear",
                image_url="https://example.com/blue-shirt.jpg",
                size=["M", "L", "XL"],
                color=["Blue"],
                style="Casual",
                price=49.99
            ),
            Product(
                id="test_003",
                name="Black Business Suit",
                description="Professional black business suit for office wear",
                image_url="https://example.com/black-suit.jpg",
                size=["M", "L"],
                color=["Black"],
                style="Business",
                price=299.99
            )
        ]
    
    def test_calculate_exact_match_score(self, catalog_service, sample_products):
        """Test exact match score calculation."""
        product = sample_products[0]  # Red Evening Dress
        
        # Test exact match
        score = catalog_service._calculate_exact_match_score("Red Evening Dress", product)
        assert score > 0.8  # Should have high score for exact match
        
        # Test partial match
        score = catalog_service._calculate_exact_match_score("red dress", product)
        assert 0.3 < score < 0.8  # Should have moderate score
        
        # Test style match
        score = catalog_service._calculate_exact_match_score("evening", product)
        assert score > 0.1  # Should have some score for style match
        
        # Test no match
        score = catalog_service._calculate_exact_match_score("completely different", product)
        assert score == 0.0  # Should have no score
    
    def test_calculate_attribute_boost(self, catalog_service, sample_products):
        """Test attribute boost calculation."""
        product = sample_products[0]  # Red Evening Dress
        
        # Test style boost
        boost = catalog_service._calculate_attribute_boost("evening wear", product)
        assert boost >= catalog_service.ranking_config.style_match_boost
        
        # Test color boost
        boost = catalog_service._calculate_attribute_boost("red clothing", product)
        assert boost >= catalog_service.ranking_config.color_match_boost
        
        # Test combined boost
        boost = catalog_service._calculate_attribute_boost("red evening dress", product)
        expected_boost = (catalog_service.ranking_config.style_match_boost + 
                         catalog_service.ranking_config.color_match_boost)
        assert boost >= expected_boost
    
    def test_rerank_results(self, catalog_service, sample_products):
        """Test result re-ranking algorithm."""
        # Create mock search results
        matches = [
            ProductMatch(
                product=sample_products[0],
                score=0.8,
                reasoning="Semantic similarity"
            ),
            ProductMatch(
                product=sample_products[1],
                score=0.6,
                reasoning="Semantic similarity"
            ),
            ProductMatch(
                product=sample_products[2],
                score=0.7,
                reasoning="Semantic similarity"
            )
        ]
        
        # Re-rank with query that should boost the evening dress
        reranked = catalog_service._rerank_results("red evening dress", matches)
        
        # Should still have all results (above threshold)
        assert len(reranked) == 3
        
        # Results should be sorted by score (descending)
        scores = [m.score for m in reranked]
        assert scores == sorted(scores, reverse=True)
        
        # The red evening dress should likely be first due to exact matches
        assert reranked[0].product.id == "test_001"
    
    @pytest.mark.asyncio
    async def test_search_products_success(self, catalog_service):
        """Test successful product search."""
        # Mock RAG service search results
        mock_matches = [
            ProductMatch(
                product=Product(
                    id="test_001",
                    name="Red Dress",
                    description="Beautiful red dress",
                    image_url="https://example.com/dress.jpg",
                    size=["M"],
                    color=["Red"],
                    style="Evening",
                    price=199.99
                ),
                score=0.9,
                reasoning="High similarity"
            )
        ]
        
        catalog_service.rag_service.search_products.return_value = mock_matches
        
        # Perform search
        results = await catalog_service.search_products(
            query="red dress",
            tenant_id="test",
            top_k=10
        )
        
        assert len(results) == 1
        assert results[0].product.id == "test_001"
        
        # Verify RAG service was called correctly
        catalog_service.rag_service.search_products.assert_called_once()
        call_args = catalog_service.rag_service.search_products.call_args
        assert call_args[1]["query"] == "red dress"
        assert call_args[1]["tenant_id"] == "test"
        assert call_args[1]["top_k"] == 20  # Should request more for re-ranking
    
    @pytest.mark.asyncio
    async def test_search_products_no_advanced_ranking(self, catalog_service):
        """Test product search without advanced ranking."""
        mock_matches = [
            ProductMatch(
                product=Product(
                    id="test_001",
                    name="Red Dress",
                    description="Beautiful red dress",
                    image_url="https://example.com/dress.jpg",
                    size=["M"],
                    color=["Red"],
                    style="Evening",
                    price=199.99
                ),
                score=0.9,
                reasoning="High similarity"
            )
        ]
        
        catalog_service.rag_service.search_products.return_value = mock_matches
        
        # Perform search without advanced ranking
        results = await catalog_service.search_products(
            query="red dress",
            tenant_id="test",
            top_k=10,
            use_advanced_ranking=False
        )
        
        assert len(results) == 1
        
        # Should request exact number without re-ranking
        call_args = catalog_service.rag_service.search_products.call_args
        assert call_args[1]["top_k"] == 10
    
    @pytest.mark.asyncio
    async def test_get_product_recommendations(self, catalog_service, sample_products):
        """Test getting product recommendations."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products]
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Mock search results (excluding the reference product)
        mock_matches = [
            ProductMatch(
                product=sample_products[2],  # Business suit
                score=0.7,
                reasoning="Similar style"
            )
        ]
        
        catalog_service.rag_service.search_products.return_value = mock_matches
        
        # Get recommendations for the evening dress
        recommendations = await catalog_service.get_product_recommendations(
            product_id="test_001",
            tenant_id="test",
            top_k=5
        )
        
        assert len(recommendations) == 1
        assert recommendations[0].product.id == "test_003"
        assert "Similar to Red Evening Dress" in recommendations[0].reasoning
    
    @pytest.mark.asyncio
    async def test_get_product_recommendations_product_not_found(self, catalog_service, sample_products):
        """Test getting recommendations for non-existent product."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products]
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Try to get recommendations for non-existent product
        with pytest.raises(CatalogLoadError, match="Product nonexistent not found"):
            await catalog_service.get_product_recommendations(
                product_id="nonexistent",
                tenant_id="test",
                top_k=5
            )
    
    @pytest.mark.asyncio
    async def test_validate_catalog_integrity_success(self, catalog_service, sample_products):
        """Test catalog integrity validation - success case."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products]
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Mock RAG service responses
        catalog_service.rag_service.get_tenant_stats.return_value = {
            "exists": True,
            "index_size": 3
        }
        catalog_service.rag_service.search_products.return_value = []
        
        # Validate integrity
        results = await catalog_service.validate_catalog_integrity("test")
        
        assert results["tenant_id"] == "test"
        assert results["catalog_valid"] == True
        assert results["index_valid"] == True
        assert len(results["issues"]) == 0
        assert results["stats"]["product_count"] == 3
        assert results["stats"]["search_functional"] == True
    
    @pytest.mark.asyncio
    async def test_validate_catalog_integrity_missing_catalog(self, catalog_service):
        """Test catalog integrity validation - missing catalog."""
        results = await catalog_service.validate_catalog_integrity("nonexistent")
        
        assert results["catalog_valid"] == False
        assert "Catalog file not found" in results["issues"][0]
    
    @pytest.mark.asyncio
    async def test_validate_catalog_integrity_missing_index(self, catalog_service, sample_products):
        """Test catalog integrity validation - missing index."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products]
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Mock missing index
        catalog_service.rag_service.get_tenant_stats.side_effect = TenantIndexNotFoundError("Index not found")
        
        results = await catalog_service.validate_catalog_integrity("test")
        
        assert results["catalog_valid"] == True
        assert results["index_valid"] == False
        assert "FAISS index not found" in results["issues"]
    
    @pytest.mark.asyncio
    async def test_validate_catalog_integrity_size_mismatch(self, catalog_service, sample_products):
        """Test catalog integrity validation - size mismatch."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products]
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Mock index with different size
        catalog_service.rag_service.get_tenant_stats.return_value = {
            "exists": True,
            "index_size": 5  # Different from catalog size (3)
        }
        
        results = await catalog_service.validate_catalog_integrity("test")
        
        assert results["catalog_valid"] == True
        assert results["index_valid"] == True
        assert any("size mismatch" in issue for issue in results["issues"])
    
    @pytest.mark.asyncio
    async def test_rebuild_tenant_catalog(self, catalog_service):
        """Test rebuilding a tenant catalog."""
        # Mock RAG service
        catalog_service.rag_service.create_tenant_index.return_value = None
        
        # Rebuild catalog
        results = await catalog_service.rebuild_tenant_catalog(
            tenant_id="test",
            num_products=10,
            force=True
        )
        
        assert results["success"] == True
        assert results["tenant_id"] == "test"
        assert results["products_generated"] == 10
        assert results["products_indexed"] == 10
        
        # Verify catalog file was created
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        assert catalog_path.exists()
        
        # Verify RAG service was called
        catalog_service.rag_service.create_tenant_index.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_rebuild_tenant_catalog_already_exists(self, catalog_service):
        """Test rebuilding catalog when it already exists without force."""
        # Create existing catalog
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        catalog_path.write_text('{"tenant_id": "test", "products": []}')
        
        # Try to rebuild without force
        with pytest.raises(CatalogLoadError, match="already exists"):
            await catalog_service.rebuild_tenant_catalog(
                tenant_id="test",
                num_products=10,
                force=False
            )
    
    @pytest.mark.asyncio
    async def test_get_catalog_stats(self, catalog_service, sample_products):
        """Test getting catalog statistics."""
        # Create catalog file
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in sample_products],
            "metadata": {"generated_at": "2024-01-01T00:00:00Z"}
        }
        
        catalog_path = Path(catalog_service.catalog_base_path) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Mock RAG service
        catalog_service.rag_service.get_tenant_stats.return_value = {
            "index_size": 3,
            "embedding_dimension": 1536
        }
        
        # Get stats
        stats = await catalog_service.get_catalog_stats("test")
        
        assert stats["tenant_id"] == "test"
        assert stats["total_products"] == 3
        assert "Evening" in stats["styles"]
        assert "Casual" in stats["styles"]
        assert "Business" in stats["styles"]
        assert stats["price_stats"]["min"] == 49.99
        assert stats["price_stats"]["max"] == 299.99
        assert stats["last_updated"] == "2024-01-01T00:00:00Z"


class TestSearchRankingConfig:
    """Test search ranking configuration."""
    
    def test_default_config(self):
        """Test default ranking configuration."""
        config = SearchRankingConfig()
        
        assert config.semantic_weight == 0.7
        assert config.exact_match_boost == 0.3
        assert config.style_match_boost == 0.2
        assert config.color_match_boost == 0.15
        assert config.price_relevance_weight == 0.1
        assert config.min_score_threshold == 0.1
    
    def test_custom_config(self):
        """Test custom ranking configuration."""
        config = SearchRankingConfig(
            semantic_weight=0.8,
            exact_match_boost=0.4,
            min_score_threshold=0.2
        )
        
        assert config.semantic_weight == 0.8
        assert config.exact_match_boost == 0.4
        assert config.min_score_threshold == 0.2
        # Other values should remain default
        assert config.style_match_boost == 0.2