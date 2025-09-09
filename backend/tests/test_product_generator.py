"""
Tests for the product generator functionality.

This module tests the generation of dummy product catalogs.
"""

import json
import tempfile
from pathlib import Path
import pytest

import sys
sys.path.append(str(Path(__file__).parent.parent))

from catalog.product_generator import ProductGenerator
from models.product import Product


class TestProductGenerator:
    """Test the ProductGenerator class."""
    
    @pytest.fixture
    def generator(self):
        """Create a product generator instance."""
        return ProductGenerator(base_image_url="https://test.example.com/images")
    
    def test_init(self, generator):
        """Test generator initialization."""
        assert generator.base_image_url == "https://test.example.com/images"
        assert len(generator.CLOTHING_CATEGORIES) == 5
        assert "Dresses" in generator.CLOTHING_CATEGORIES
        assert "Tops" in generator.CLOTHING_CATEGORIES
        assert "Bottoms" in generator.CLOTHING_CATEGORIES
        assert "Shoes" in generator.CLOTHING_CATEGORIES
        assert "Accessories" in generator.CLOTHING_CATEGORIES
    
    def test_generate_product_name(self, generator):
        """Test product name generation."""
        name = generator._generate_product_name("Dresses", "Evening", ["Red", "Black"])
        
        # Should contain style
        assert "Evening" in name
        
        # Should contain an adjective
        assert any(adj in name for adj in generator.ADJECTIVES)
        
        # Name should be reasonable length
        assert 10 <= len(name) <= 50
    
    def test_generate_product_description(self, generator):
        """Test product description generation."""
        description = generator._generate_product_description(
            "Dresses", "Evening", ["Red", "Black"], "Elegant Red Evening Dress"
        )
        
        # Should contain style
        assert "evening" in description.lower()
        
        # Should be a proper sentence
        assert description.endswith(".")
        assert description[0].isupper()
        
        # Should be reasonable length
        assert 50 <= len(description) <= 300
    
    def test_generate_image_url(self, generator):
        """Test image URL generation."""
        url = generator._generate_image_url("test_001", "Dresses", "Evening")
        
        assert url.startswith("https://test.example.com/images/")
        assert url.endswith(".jpg")
        assert "dresses_evening_test_001" in url.lower()
    
    def test_generate_single_product_with_category(self, generator):
        """Test generating a single product with specified category."""
        product = generator.generate_product("test_001", "Dresses")
        
        # Verify basic structure
        assert isinstance(product, Product)
        assert product.id == "test_001"
        assert product.name
        assert product.description
        assert product.image_url
        assert product.price > 0
        
        # Verify category-specific attributes
        assert product.style in generator.CLOTHING_CATEGORIES["Dresses"]["styles"]
        assert all(color in generator.CLOTHING_CATEGORIES["Dresses"]["colors"] for color in product.color)
        assert all(size in generator.CLOTHING_CATEGORIES["Dresses"]["sizes"] for size in product.size)
        
        # Verify price range
        price_min, price_max = generator.CLOTHING_CATEGORIES["Dresses"]["price_range"]
        assert price_min <= product.price <= price_max
        
        # Verify collections
        assert 1 <= len(product.color) <= 3
        assert 2 <= len(product.size) <= 6
    
    def test_generate_single_product_random_category(self, generator):
        """Test generating a single product with random category."""
        product = generator.generate_product("test_002")
        
        # Should still be valid
        assert isinstance(product, Product)
        assert product.id == "test_002"
        assert product.name
        assert product.description
        assert product.image_url
        assert product.price > 0
        
        # Style should be from one of the categories
        all_styles = []
        for category_data in generator.CLOTHING_CATEGORIES.values():
            all_styles.extend(category_data["styles"])
        assert product.style in all_styles
    
    def test_generate_catalog_small(self, generator):
        """Test generating a small catalog."""
        products = generator.generate_catalog(num_products=10, tenant_id="test")
        
        assert len(products) == 10
        
        # Verify all products have correct tenant prefix
        for i, product in enumerate(products, 1):
            expected_id = f"test_prod_{i:03d}"
            assert product.id == expected_id
        
        # Verify all products are valid
        for product in products:
            assert isinstance(product, Product)
            assert product.name
            assert product.description
            assert product.image_url
            assert product.price > 0
            assert len(product.color) >= 1
            assert len(product.size) >= 1
    
    def test_generate_catalog_large(self, generator):
        """Test generating a larger catalog."""
        products = generator.generate_catalog(num_products=100, tenant_id="large_test")
        
        assert len(products) == 100
        
        # Check distribution across categories
        styles = {}
        for product in products:
            styles[product.style] = styles.get(product.style, 0) + 1
        
        # Should have multiple styles
        assert len(styles) > 5
        
        # Each category should have some products
        categories = list(generator.CLOTHING_CATEGORIES.keys())
        category_styles = {}
        for category, data in generator.CLOTHING_CATEGORIES.items():
            for style in data["styles"]:
                category_styles[style] = category
        
        represented_categories = set()
        for style in styles.keys():
            if style in category_styles:
                represented_categories.add(category_styles[style])
        
        # Should have products from all categories
        assert len(represented_categories) == len(categories)
    
    def test_generate_catalog_distribution(self, generator):
        """Test that catalog generation distributes products evenly across categories."""
        products = generator.generate_catalog(num_products=50, tenant_id="dist_test")
        
        # Count products per category
        category_counts = {}
        for product in products:
            # Find which category this style belongs to
            for category, data in generator.CLOTHING_CATEGORIES.items():
                if product.style in data["styles"]:
                    category_counts[category] = category_counts.get(category, 0) + 1
                    break
        
        # Should have products in all categories
        assert len(category_counts) == len(generator.CLOTHING_CATEGORIES)
        
        # Distribution should be relatively even
        expected_per_category = 50 // len(generator.CLOTHING_CATEGORIES)
        for count in category_counts.values():
            # Allow some variance but should be roughly even
            assert expected_per_category - 2 <= count <= expected_per_category + 2
    
    def test_save_catalog_to_file(self, generator):
        """Test saving catalog to JSON file."""
        products = generator.generate_catalog(num_products=5, tenant_id="save_test")
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name
        
        try:
            generator.save_catalog_to_file(products, temp_path, "save_test")
            
            # Verify file exists
            assert Path(temp_path).exists()
            
            # Verify file content
            with open(temp_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Check structure
            assert data["tenant_id"] == "save_test"
            assert len(data["products"]) == 5
            assert "metadata" in data
            assert data["metadata"]["total_products"] == 5
            assert "categories" in data["metadata"]
            assert "generated_at" in data["metadata"]
            
            # Verify product data
            for i, product_data in enumerate(data["products"]):
                # Should be valid product data
                product = Product(**product_data)
                assert product.id == f"save_test_prod_{i+1:03d}"
                
        finally:
            Path(temp_path).unlink()
    
    def test_save_catalog_creates_directory(self, generator):
        """Test that saving catalog creates directory if it doesn't exist."""
        products = generator.generate_catalog(num_products=3, tenant_id="dir_test")
        
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create path with non-existent subdirectory
            catalog_path = Path(temp_dir) / "subdir" / "catalog.json"
            
            generator.save_catalog_to_file(products, str(catalog_path), "dir_test")
            
            # Verify file was created
            assert catalog_path.exists()
            
            # Verify content
            with open(catalog_path, 'r') as f:
                data = json.load(f)
            assert len(data["products"]) == 3
    
    def test_generate_and_save_catalog(self, generator):
        """Test the combined generate and save method."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name
        
        try:
            products = generator.generate_and_save_catalog(
                file_path=temp_path,
                num_products=8,
                tenant_id="combined_test"
            )
            
            # Verify return value
            assert len(products) == 8
            assert all(p.id.startswith("combined_test_prod_") for p in products)
            
            # Verify file was created
            assert Path(temp_path).exists()
            
            # Verify file content matches returned products
            with open(temp_path, 'r') as f:
                data = json.load(f)
            
            assert len(data["products"]) == 8
            assert data["tenant_id"] == "combined_test"
            
            # Verify products match
            for i, (product, product_data) in enumerate(zip(products, data["products"])):
                assert product.id == product_data["id"]
                assert product.name == product_data["name"]
                assert product.price == product_data["price"]
                
        finally:
            Path(temp_path).unlink()
    
    def test_product_variety(self, generator):
        """Test that generated products have good variety."""
        products = generator.generate_catalog(num_products=50, tenant_id="variety_test")
        
        # Collect attributes
        names = set(p.name for p in products)
        descriptions = set(p.description for p in products)
        styles = set(p.style for p in products)
        colors = set()
        sizes = set()
        
        for product in products:
            colors.update(product.color)
            sizes.update(product.size)
        
        # Should have variety
        assert len(names) == 50  # All names should be unique
        assert len(descriptions) >= 40  # Most descriptions should be unique
        assert len(styles) >= 10  # Should have many different styles
        assert len(colors) >= 8  # Should use many colors
        assert len(sizes) >= 8  # Should use many sizes
    
    def test_price_distribution(self, generator):
        """Test that prices are well distributed."""
        products = generator.generate_catalog(num_products=100, tenant_id="price_test")
        
        prices = [p.price for p in products]
        
        # Should have variety in prices
        assert min(prices) >= 14.99  # Minimum from accessories
        assert max(prices) <= 399.99  # Maximum from shoes
        
        # Should have good distribution
        price_ranges = {
            "low": sum(1 for p in prices if p < 50),
            "medium": sum(1 for p in prices if 50 <= p < 150),
            "high": sum(1 for p in prices if p >= 150)
        }
        
        # Each range should have some products
        assert price_ranges["low"] > 0
        assert price_ranges["medium"] > 0
        assert price_ranges["high"] > 0
    
    def test_image_url_format(self, generator):
        """Test that image URLs are properly formatted."""
        products = generator.generate_catalog(num_products=10, tenant_id="url_test")
        
        for product in products:
            url = product.image_url
            
            # Should start with base URL
            assert url.startswith("https://test.example.com/images/")
            
            # Should end with .jpg
            assert url.endswith(".jpg")
            
            # Should contain product ID
            assert product.id in url
            
            # Should be valid URL format (no spaces, proper characters)
            assert " " not in url
            assert url.count("//") == 1  # Only in https://
    
    def test_consistent_generation(self, generator):
        """Test that generation is consistent for same inputs."""
        # Note: This test assumes deterministic behavior with same random seed
        # In practice, products will be different each time due to randomness
        
        product1 = generator.generate_product("consistent_001", "Dresses")
        product2 = generator.generate_product("consistent_001", "Dresses")
        
        # IDs should be the same (input parameter)
        assert product1.id == product2.id
        
        # But other attributes will likely be different due to randomness
        # This is expected behavior for a generator
        
        # Both should be valid products
        assert isinstance(product1, Product)
        assert isinstance(product2, Product)
        assert product1.style in generator.CLOTHING_CATEGORIES["Dresses"]["styles"]
        assert product2.style in generator.CLOTHING_CATEGORIES["Dresses"]["styles"]