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
        assert score == 0.0  # Should have no score.3 < score < 0.8  # Should have moderate score
        
        # Test style match
        score = catalog_service._calculate_exact_match_score("evening", product)
        assert score > 0.1  # Should have some score for style match
        
        # Test no match
        score = catalog_service._calculate_exact_match_score("completely different", product)
        assert score == 0.0  # Should have no scoreDress
        
        # Test exact match
        score = catalog_service._calculate_exact_match_score("Red Evening Dress", product)
        assert score > 0.8  # Should have high score for exact match
        
        # Test partial match
        score = catalog_service._calculate_exact_match_score("red dress", product)
        assert 0 )
        ]
    
    def test_calculate_exact_match_score(self, catalog_service, sample_products):
        """Test exact match score calculation."""
        product = sample_products[0]  # Red Evening (
                id="test_003",
                name="Black Business Suit",
                description="Professional black business suit for office wear",
                image_url="https://example.com/black-suit.jpg",
                size=["M", "L"],
                color=["Black"],
                style="Business",
                price=299.99
               
    @pytest.fixture
    def sample_products(self):
                id="test_002",
            ),
            Product    name="Blue Casual Shirt",
                description="Comfortable blue casual shirt for everyday wear",
                image_url="https://example.com/blue-shirt.jpg",
                size=["M", "L", "XL"],
                color=["Blue"],
                style="Casual",
                price=49.99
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
     import pytestfigor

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

class TestCatalogService:
    """Test catalog service functionality."""
    
    @pytest.fixture
    def mock_rag_service(self):
        """Create mock RAG service."""
        mock = Mock()
        
from backend.models.product import Product, ProductMatch
from backend.services.rag_service import TenantIndexNotFoundError
from backend.catalog.catalog_service import CatalogLoadErr
import json
from pathlib import Path
from unittest.mock import Mock, AsyncMock
from backend.catalog.catalog_service import CatalogService, SearchRankingCon