#!/usr/bin/env python3
"""
Simple integration test for catalog functionality.

Tests the core product generation and catalog management without complex imports.
"""

import json
import tempfile
import time
from pathlib import Path
from typing import List, Dict, Any
from pydantic import BaseModel, Field


class Product(BaseModel):
    """Product data model."""
    id: str = Field(..., description="Unique identifier for the product")
    name: str = Field(..., description="Product name")
    description: str = Field(..., description="Product description")
    image_url: str = Field(..., description="URL to product image")
    size: List[str] = Field(..., description="Available sizes")
    color: List[str] = Field(..., description="Available colors")
    style: str = Field(..., description="Product style category")
    price: float = Field(..., description="Product price")


def test_product_catalog_generation():
    """Test generating a product catalog."""
    print("Testing product catalog generation...")
    
    # Load the generated catalog
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    if not catalog_path.exists():
        print("❌ Product catalog file not found!")
        return False
    
    try:
        with open(catalog_path, 'r') as f:
            catalog_data = json.load(f)
        
        # Validate catalog structure
        assert "tenant_id" in catalog_data
        assert "products" in catalog_data
        assert "metadata" in catalog_data
        
        products_data = catalog_data["products"]
        metadata = catalog_data["metadata"]
        
        print(f"✓ Loaded catalog with {len(products_data)} products")
        
        # Validate metadata
        assert metadata["total_products"] == len(products_data)
        assert "categories" in metadata
        assert "generated_at" in metadata
        
        print(f"✓ Catalog metadata is valid")
        
        # Validate products
        products = []
        for i, product_data in enumerate(products_data):
            try:
                product = Product(**product_data)
                products.append(product)
            except Exception as e:
                print(f"❌ Invalid product at index {i}: {e}")
                return False
        
        print(f"✓ All {len(products)} products are valid")
        
        # Test product variety
        styles = set(p.style for p in products)
        colors = set()
        sizes = set()
        
        for product in products:
            colors.update(product.color)
            sizes.update(product.size)
        
        print(f"✓ Product variety: {len(styles)} styles, {len(colors)} colors, {len(sizes)} sizes")
        
        # Test price distribution
        prices = [p.price for p in products]
        min_price = min(prices)
        max_price = max(prices)
        avg_price = sum(prices) / len(prices)
        
        print(f"✓ Price range: ${min_price:.2f} - ${max_price:.2f} (avg: ${avg_price:.2f})")
        
        # Test ID format
        for product in products:
            assert product.id.startswith("default_prod_")
            assert len(product.id.split("_")) == 3
        
        print(f"✓ All product IDs follow correct format")
        
        # Test required fields
        for product in products:
            assert product.name
            assert product.description
            assert product.image_url.startswith("https://")
            assert len(product.size) >= 1
            assert len(product.color) >= 1
            assert product.style
            assert product.price > 0
        
        print(f"✓ All products have required fields")
        
        return True
        
    except Exception as e:
        print(f"❌ Catalog validation failed: {e}")
        return False


def test_catalog_search_simulation():
    """Test simulated search functionality."""
    print("\nTesting catalog search simulation...")
    
    # Load catalog
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    
    products = [Product(**p) for p in catalog_data["products"]]
    
    def simple_text_search(query: str, products: List[Product], top_k: int = 5) -> List[Product]:
        """Simple text-based search for testing."""
        query_lower = query.lower()
        query_terms = set(query_lower.split())
        
        scored_products = []
        
        for product in products:
            score = 0.0
            
            # Check name matches
            name_terms = set(product.name.lower().split())
            name_matches = len(query_terms.intersection(name_terms))
            score += name_matches * 0.4
            
            # Check description matches
            desc_terms = set(product.description.lower().split())
            desc_matches = len(query_terms.intersection(desc_terms))
            score += desc_matches * 0.3
            
            # Check style matches
            if product.style.lower() in query_lower:
                score += 0.2
            
            # Check color matches
            for color in product.color:
                if color.lower() in query_lower:
                    score += 0.1
                    break
            
            if score > 0:
                scored_products.append((product, score))
        
        # Sort by score and return top results
        scored_products.sort(key=lambda x: x[1], reverse=True)
        return [p for p, s in scored_products[:top_k]]
    
    # Test search scenarios
    test_queries = [
        "red dress",
        "evening wear",
        "casual shirt",
        "black clothing",
        "summer dress",
        "business attire",
        "blue jeans",
        "comfortable shoes"
    ]
    
    for query in test_queries:
        results = simple_text_search(query, products, top_k=3)
        print(f"✓ Query '{query}': found {len(results)} results")
        
        if results:
            # Show top result
            top_result = results[0]
            print(f"  Top result: {top_result.name} ({top_result.style})")
    
    print("✓ Search simulation completed successfully")
    return True


def test_catalog_statistics():
    """Test catalog statistics and analysis."""
    print("\nTesting catalog statistics...")
    
    # Load catalog
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    
    products = [Product(**p) for p in catalog_data["products"]]
    
    # Style distribution
    style_counts = {}
    for product in products:
        style_counts[product.style] = style_counts.get(product.style, 0) + 1
    
    print(f"✓ Style distribution:")
    for style, count in sorted(style_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"  {style}: {count}")
    
    # Color distribution
    color_counts = {}
    for product in products:
        for color in product.color:
            color_counts[color] = color_counts.get(color, 0) + 1
    
    print(f"✓ Top colors:")
    for color, count in sorted(color_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"  {color}: {count}")
    
    # Price analysis
    prices = [p.price for p in products]
    price_ranges = {
        "Under $50": sum(1 for p in prices if p < 50),
        "$50-$100": sum(1 for p in prices if 50 <= p < 100),
        "$100-$200": sum(1 for p in prices if 100 <= p < 200),
        "Over $200": sum(1 for p in prices if p >= 200)
    }
    
    print(f"✓ Price distribution:")
    for range_name, count in price_ranges.items():
        percentage = (count / len(prices)) * 100
        print(f"  {range_name}: {count} ({percentage:.1f}%)")
    
    # Size analysis
    size_counts = {}
    for product in products:
        for size in product.size:
            size_counts[size] = size_counts.get(size, 0) + 1
    
    print(f"✓ Common sizes:")
    for size, count in sorted(size_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"  {size}: {count}")
    
    return True


def test_performance_characteristics():
    """Test performance characteristics of catalog operations."""
    print("\nTesting performance characteristics...")
    
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    # Test loading performance
    start_time = time.time()
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    load_time = time.time() - start_time
    
    print(f"✓ Catalog loading: {load_time:.3f}s")
    
    # Test parsing performance
    start_time = time.time()
    products = [Product(**p) for p in catalog_data["products"]]
    parse_time = time.time() - start_time
    
    print(f"✓ Product parsing: {parse_time:.3f}s for {len(products)} products")
    
    # Test search performance (simple text search)
    def benchmark_search(query: str, iterations: int = 100):
        start_time = time.time()
        for _ in range(iterations):
            # Simple search simulation
            results = []
            query_lower = query.lower()
            for product in products:
                if (query_lower in product.name.lower() or 
                    query_lower in product.description.lower() or
                    query_lower in product.style.lower()):
                    results.append(product)
                if len(results) >= 10:  # Limit results
                    break
        
        total_time = time.time() - start_time
        avg_time = total_time / iterations
        return avg_time, len(results)
    
    avg_time, result_count = benchmark_search("dress", iterations=100)
    print(f"✓ Search performance: {avg_time:.4f}s per query (found {result_count} results)")
    
    # Test memory usage estimation
    import sys
    catalog_size = sys.getsizeof(catalog_data)
    products_size = sum(sys.getsizeof(p.model_dump()) for p in products)
    
    print(f"✓ Memory usage: ~{catalog_size // 1024}KB catalog, ~{products_size // 1024}KB products")
    
    return True


def main():
    """Run all tests."""
    print("Running Catalog Management System Tests")
    print("=" * 50)
    
    tests = [
        test_product_catalog_generation,
        test_catalog_search_simulation,
        test_catalog_statistics,
        test_performance_characteristics
    ]
    
    passed = 0
    failed = 0
    
    for test_func in tests:
        try:
            if test_func():
                passed += 1
            else:
                failed += 1
        except Exception as e:
            print(f"❌ Test {test_func.__name__} failed with exception: {e}")
            failed += 1
    
    print("\n" + "=" * 50)
    print(f"Test Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        print("🎉 All tests passed!")
        print("\nCatalog system verification complete:")
        print("- Product catalog generation ✓")
        print("- Data validation and structure ✓")
        print("- Search functionality simulation ✓")
        print("- Statistical analysis ✓")
        print("- Performance characteristics ✓")
        return True
    else:
        print("❌ Some tests failed!")
        return False


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)