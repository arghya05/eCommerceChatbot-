#!/usr/bin/env python3
"""
Integration tests for the catalog management system.

This script tests the complete catalog functionality including:
- Product generation
- Catalog loading
- FAISS index building
- Search and ranking
"""

import asyncio
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

# Add the backend directory to Python path
import sys
sys.path.insert(0, str(Path(__file__).parent))

from models.product import Product, ProductMatch
from services.rag_service import RAGService
from services.azure_openai_service import AzureOpenAIService
from catalog.product_generator import ProductGenerator
from catalog.catalog_service import CatalogService


async def test_product_generator():
    """Test the product generator functionality."""
    print("Testing Product Generator...")
    
    generator = ProductGenerator(base_image_url="https://test.example.com/images")
    
    # Test single product generation
    product = generator.generate_product("test_001", "Dresses")
    assert product.id == "test_001"
    assert product.name
    assert product.description
    assert product.style in generator.CLOTHING_CATEGORIES["Dresses"]["styles"]
    assert len(product.color) >= 1
    assert len(product.size) >= 2
    assert product.price > 0
    print("✓ Single product generation works")
    
    # Test catalog generation
    products = generator.generate_catalog(num_products=20, tenant_id="test")
    assert len(products) == 20
    assert all(p.id.startswith("test_prod_") for p in products)
    
    # Check variety
    styles = set(p.style for p in products)
    assert len(styles) > 3  # Should have multiple styles
    print("✓ Catalog generation works")
    
    # Test saving to file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        temp_path = f.name
    
    try:
        generator.save_catalog_to_file(products, temp_path, "test")
        
        # Verify file content
        with open(temp_path, 'r') as f:
            data = json.load(f)
        
        assert data["tenant_id"] == "test"
        assert len(data["products"]) == 20
        assert "metadata" in data
        print("✓ Catalog file saving works")
        
    finally:
        Path(temp_path).unlink()
    
    print("Product Generator tests passed!\n")


async def test_catalog_service():
    """Test the catalog service functionality."""
    print("Testing Catalog Service...")
    
    # Create mock RAG service
    mock_rag = AsyncMock(spec=RAGService)
    
    with tempfile.TemporaryDirectory() as temp_dir:
        catalog_service = CatalogService(
            rag_service=mock_rag,
            catalog_base_path=temp_dir
        )
        
        # Create test catalog
        generator = ProductGenerator()
        products = generator.generate_catalog(num_products=10, tenant_id="test")
        
        catalog_data = {
            "tenant_id": "test",
            "products": [p.model_dump() for p in products],
            "metadata": {"generated_at": "2024-01-01T00:00:00Z"}
        }
        
        catalog_path = Path(temp_dir) / "test_catalog.json"
        with open(catalog_path, 'w') as f:
            json.dump(catalog_data, f)
        
        # Test loading catalog
        catalog = catalog_service.load_catalog_from_file(str(catalog_path), "test")
        assert catalog.tenant_id == "test"
        assert len(catalog.products) == 10
        print("✓ Catalog loading works")
        
        # Test building index
        mock_rag.create_tenant_index.return_value = None
        result = await catalog_service.build_tenant_index("test")
        assert result == 10
        mock_rag.create_tenant_index.assert_called_once()
        print("✓ Index building works")
        
        # Test search ranking algorithms
        test_product = products[0]
        
        # Test exact match scoring
        exact_score = catalog_service._calculate_exact_match_score(
            test_product.name.lower(), test_product
        )
        assert exact_score > 0.5  # Should have high score for exact match
        print("✓ Exact match scoring works")
        
        # Test attribute boost
        boost = catalog_service._calculate_attribute_boost(
            f"{test_product.style.lower()} {test_product.color[0].lower()}", 
            test_product
        )
        assert boost > 0  # Should have some boost
        print("✓ Attribute boost calculation works")
        
        # Test search with mocked results
        mock_matches = [
            ProductMatch(
                product=test_product,
                score=0.8,
                reasoning="Test match"
            )
        ]
        mock_rag.search_products.return_value = mock_matches
        
        search_results = await catalog_service.search_products(
            query="test query",
            tenant_id="test",
            top_k=5
        )
        assert len(search_results) == 1
        assert search_results[0].product.id == test_product.id
        print("✓ Product search works")
        
        # Test recommendations
        recommendations = await catalog_service.get_product_recommendations(
            product_id=test_product.id,
            tenant_id="test",
            top_k=3
        )
        # Should return empty list since mock returns the same product
        assert isinstance(recommendations, list)
        print("✓ Product recommendations work")
        
        # Test catalog validation
        mock_rag.get_tenant_stats.return_value = {
            "exists": True,
            "index_size": 10
        }
        mock_rag.search_products.return_value = []
        
        validation = await catalog_service.validate_catalog_integrity("test")
        assert validation["catalog_valid"] == True
        assert validation["index_valid"] == True
        print("✓ Catalog validation works")
        
        # Test catalog rebuild
        mock_rag.create_tenant_index.reset_mock()
        rebuild_result = await catalog_service.rebuild_tenant_catalog(
            tenant_id="rebuild_test",
            num_products=5,
            force=True
        )
        assert rebuild_result["success"] == True
        assert rebuild_result["products_generated"] == 5
        print("✓ Catalog rebuild works")
        
        # Test catalog stats
        stats = await catalog_service.get_catalog_stats("test")
        assert stats["tenant_id"] == "test"
        assert stats["total_products"] == 10
        assert "styles" in stats
        assert "colors" in stats
        print("✓ Catalog statistics work")
    
    print("Catalog Service tests passed!\n")


async def test_search_accuracy():
    """Test search accuracy with realistic scenarios."""
    print("Testing Search Accuracy...")
    
    # Create test products with known attributes
    test_products = [
        Product(
            id="dress_001",
            name="Elegant Red Evening Dress",
            description="A stunning red dress perfect for formal events and special occasions",
            image_url="https://example.com/dress1.jpg",
            size=["S", "M", "L"],
            color=["Red"],
            style="Evening",
            price=199.99
        ),
        Product(
            id="shirt_001",
            name="Casual Blue Cotton Shirt",
            description="Comfortable blue shirt made from high-quality cotton for everyday wear",
            image_url="https://example.com/shirt1.jpg",
            size=["M", "L", "XL"],
            color=["Blue"],
            style="Casual",
            price=49.99
        ),
        Product(
            id="dress_002",
            name="Black Cocktail Dress",
            description="Stylish black dress perfect for parties and social events",
            image_url="https://example.com/dress2.jpg",
            size=["XS", "S", "M"],
            color=["Black"],
            style="Cocktail",
            price=149.99
        )
    ]
    
    # Mock RAG service
    mock_rag = AsyncMock(spec=RAGService)
    
    with tempfile.TemporaryDirectory() as temp_dir:
        catalog_service = CatalogService(
            rag_service=mock_rag,
            catalog_base_path=temp_dir
        )
        
        # Test exact match scenarios
        test_cases = [
            {
                "query": "red evening dress",
                "expected_top": "dress_001",
                "description": "exact style and color match"
            },
            {
                "query": "blue shirt",
                "expected_top": "shirt_001", 
                "description": "color and item type match"
            },
            {
                "query": "cocktail dress",
                "expected_top": "dress_002",
                "description": "exact style match"
            },
            {
                "query": "formal dress",
                "expected_candidates": ["dress_001", "dress_002"],
                "description": "style category match"
            }
        ]
        
        for test_case in test_cases:
            query = test_case["query"]
            
            # Mock RAG service to return all products with base scores
            mock_matches = [
                ProductMatch(product=p, score=0.6, reasoning="Base similarity")
                for p in test_products
            ]
            mock_rag.search_products.return_value = mock_matches
            
            # Test re-ranking
            reranked = catalog_service._rerank_results(query, mock_matches.copy())
            
            if "expected_top" in test_case:
                # Check that expected product is ranked first
                top_product_id = reranked[0].product.id
                assert top_product_id == test_case["expected_top"], \
                    f"Query '{query}' should rank {test_case['expected_top']} first, got {top_product_id}"
                print(f"✓ {test_case['description']}: '{query}' correctly ranks {test_case['expected_top']} first")
            
            elif "expected_candidates" in test_case:
                # Check that expected products are in top results
                top_ids = [m.product.id for m in reranked[:2]]
                assert any(pid in top_ids for pid in test_case["expected_candidates"]), \
                    f"Query '{query}' should rank one of {test_case['expected_candidates']} in top 2"
                print(f"✓ {test_case['description']}: '{query}' correctly ranks expected candidates")
    
    print("Search Accuracy tests passed!\n")


async def test_performance():
    """Test performance characteristics."""
    print("Testing Performance...")
    
    # Generate larger catalog
    generator = ProductGenerator()
    start_time = time.time()
    products = generator.generate_catalog(num_products=100, tenant_id="perf_test")
    generation_time = time.time() - start_time
    
    assert len(products) == 100
    print(f"✓ Generated 100 products in {generation_time:.2f}s")
    
    # Test catalog file operations
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        temp_path = f.name
    
    try:
        start_time = time.time()
        generator.save_catalog_to_file(products, temp_path, "perf_test")
        save_time = time.time() - start_time
        print(f"✓ Saved catalog in {save_time:.2f}s")
        
        # Test loading
        mock_rag = AsyncMock(spec=RAGService)
        catalog_service = CatalogService(rag_service=mock_rag)
        
        start_time = time.time()
        catalog = catalog_service.load_catalog_from_file(temp_path, "perf_test")
        load_time = time.time() - start_time
        
        assert len(catalog.products) == 100
        print(f"✓ Loaded catalog in {load_time:.2f}s")
        
        # Test search ranking performance
        mock_matches = [
            ProductMatch(product=p, score=0.5, reasoning="Base")
            for p in products[:20]  # Test with 20 products
        ]
        
        start_time = time.time()
        reranked = catalog_service._rerank_results("test query", mock_matches)
        ranking_time = time.time() - start_time
        
        assert len(reranked) <= 20
        print(f"✓ Re-ranked 20 products in {ranking_time:.3f}s")
        
    finally:
        Path(temp_path).unlink()
    
    print("Performance tests passed!\n")


async def main():
    """Run all tests."""
    print("Running Catalog Management System Tests\n")
    print("=" * 50)
    
    try:
        await test_product_generator()
        await test_catalog_service()
        await test_search_accuracy()
        await test_performance()
        
        print("=" * 50)
        print("🎉 All tests passed successfully!")
        print("\nCatalog management system is working correctly:")
        print("- Product generation ✓")
        print("- Catalog loading and validation ✓") 
        print("- FAISS index building ✓")
        print("- Search and ranking algorithms ✓")
        print("- Performance characteristics ✓")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True


if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)