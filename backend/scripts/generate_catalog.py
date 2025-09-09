#!/usr/bin/env python3
"""
Script to generate a complete product catalog with ~100 products.

This script creates a realistic product catalog for testing and development.
"""

import asyncio
import sys
import json
import random
from pathlib import Path
from typing import List, Dict, Any
from pydantic import BaseModel, Field


class Product(BaseModel):
    """Product data model representing items in the catalog."""
    id: str = Field(..., description="Unique identifier for the product")
    name: str = Field(..., description="Product name")
    description: str = Field(..., description="Product description")
    image_url: str = Field(..., description="URL to product image")
    size: List[str] = Field(..., description="Available sizes")
    color: List[str] = Field(..., description="Available colors")
    style: str = Field(..., description="Product style category")
    price: float = Field(..., description="Product price")


class ProductGenerator:
    """Generator for creating dummy product catalogs."""
    
    # Product data templates
    CLOTHING_CATEGORIES = {
        "Dresses": {
            "styles": ["Evening", "Casual", "Business", "Summer", "Cocktail", "Maxi", "Mini"],
            "colors": ["Black", "Red", "Blue", "White", "Green", "Pink", "Purple", "Yellow", "Navy", "Burgundy"],
            "sizes": ["XS", "S", "M", "L", "XL", "XXL"],
            "price_range": (29.99, 299.99),
            "descriptions": [
                "elegant and sophisticated",
                "comfortable and stylish",
                "perfect for special occasions",
                "versatile and timeless",
                "trendy and fashionable",
                "classic and refined",
                "modern and chic",
                "flattering and comfortable"
            ]
        },
        "Tops": {
            "styles": ["Blouse", "T-Shirt", "Tank Top", "Sweater", "Cardigan", "Hoodie", "Polo"],
            "colors": ["White", "Black", "Gray", "Blue", "Red", "Green", "Pink", "Beige", "Navy", "Cream"],
            "sizes": ["XS", "S", "M", "L", "XL", "XXL"],
            "price_range": (19.99, 149.99),
            "descriptions": [
                "soft and breathable fabric",
                "perfect for layering",
                "comfortable everyday wear",
                "professional and polished",
                "casual and relaxed fit",
                "premium quality material",
                "versatile wardrobe staple",
                "stylish and comfortable"
            ]
        },
        "Bottoms": {
            "styles": ["Jeans", "Trousers", "Shorts", "Skirt", "Leggings", "Chinos", "Joggers"],
            "colors": ["Blue", "Black", "Gray", "White", "Khaki", "Navy", "Brown", "Olive", "Burgundy"],
            "sizes": ["XS", "S", "M", "L", "XL", "XXL", "28", "30", "32", "34", "36", "38"],
            "price_range": (24.99, 199.99),
            "descriptions": [
                "comfortable stretch fabric",
                "flattering fit and cut",
                "durable and long-lasting",
                "perfect for any occasion",
                "classic and timeless style",
                "modern and trendy design",
                "versatile and practical",
                "high-quality construction"
            ]
        },
        "Shoes": {
            "styles": ["Sneakers", "Heels", "Flats", "Boots", "Sandals", "Loafers", "Oxfords"],
            "colors": ["Black", "Brown", "White", "Tan", "Navy", "Red", "Gray", "Beige", "Gold", "Silver"],
            "sizes": ["5", "5.5", "6", "6.5", "7", "7.5", "8", "8.5", "9", "9.5", "10", "10.5", "11"],
            "price_range": (39.99, 399.99),
            "descriptions": [
                "comfortable all-day wear",
                "premium leather construction",
                "stylish and versatile",
                "perfect for any occasion",
                "durable and well-crafted",
                "elegant and sophisticated",
                "casual and comfortable",
                "professional and polished"
            ]
        },
        "Accessories": {
            "styles": ["Handbag", "Wallet", "Scarf", "Belt", "Hat", "Jewelry", "Sunglasses"],
            "colors": ["Black", "Brown", "Tan", "Red", "Blue", "Gold", "Silver", "Pink", "White", "Navy"],
            "sizes": ["One Size", "Small", "Medium", "Large"],
            "price_range": (14.99, 249.99),
            "descriptions": [
                "perfect finishing touch",
                "high-quality materials",
                "stylish and functional",
                "elegant and timeless",
                "versatile and practical",
                "premium craftsmanship",
                "fashionable and trendy",
                "classic and sophisticated"
            ]
        }
    }
    
    ADJECTIVES = [
        "Elegant", "Classic", "Modern", "Vintage", "Chic", "Sophisticated", "Casual", "Trendy",
        "Stylish", "Comfortable", "Luxurious", "Premium", "Designer", "Essential", "Perfect",
        "Beautiful", "Stunning", "Gorgeous", "Fabulous", "Amazing", "Incredible", "Outstanding"
    ]
    
    MATERIALS = [
        "Cotton", "Silk", "Wool", "Linen", "Polyester", "Leather", "Denim", "Cashmere",
        "Satin", "Chiffon", "Velvet", "Suede", "Canvas", "Mesh", "Knit"
    ]
    
    def __init__(self, base_image_url: str = "https://example.com/images"):
        self.base_image_url = base_image_url.rstrip('/')
    
    def _generate_product_name(self, category: str, style: str, colors: List[str]) -> str:
        """Generate a realistic product name."""
        adjective = random.choice(self.ADJECTIVES)
        color = colors[0] if colors else ""
        material = random.choice(self.MATERIALS) if random.random() > 0.5 else ""
        
        parts = [adjective]
        if color and random.random() > 0.3:
            parts.append(color)
        if material and random.random() > 0.6:
            parts.append(material)
        parts.append(style)
        
        return " ".join(parts)
    
    def _generate_product_description(self, category: str, style: str, colors: List[str], name: str) -> str:
        """Generate a realistic product description."""
        category_data = self.CLOTHING_CATEGORIES[category]
        base_desc = random.choice(category_data["descriptions"])
        
        # Add specific details
        details = []
        if len(colors) > 1:
            details.append(f"available in {', '.join(colors[:3])}")
        
        if random.random() > 0.5:
            material = random.choice(self.MATERIALS).lower()
            details.append(f"made from high-quality {material}")
        
        if random.random() > 0.6:
            occasions = {
                "Evening": "perfect for formal events and special occasions",
                "Casual": "ideal for everyday wear and relaxed settings",
                "Business": "suitable for professional environments",
                "Summer": "great for warm weather and outdoor activities",
                "Cocktail": "perfect for parties and social events"
            }
            if style in occasions:
                details.append(occasions[style])
        
        description_parts = [f"A {base_desc} {style.lower()}"]
        if details:
            description_parts.append(", ".join(details))
        
        return ". ".join(description_parts) + "."
    
    def _generate_image_url(self, product_id: str, category: str, style: str) -> str:
        """Generate a realistic image URL."""
        filename = f"{category.lower()}_{style.lower()}_{product_id}.jpg"
        return f"{self.base_image_url}/{filename}"
    
    def generate_product(self, product_id: str, category: str = None) -> Product:
        """Generate a single product."""
        if category is None:
            category = random.choice(list(self.CLOTHING_CATEGORIES.keys()))
        
        category_data = self.CLOTHING_CATEGORIES[category]
        
        # Select random attributes
        style = random.choice(category_data["styles"])
        
        # Select 1-3 colors
        num_colors = random.choices([1, 2, 3], weights=[0.6, 0.3, 0.1])[0]
        colors = random.sample(category_data["colors"], min(num_colors, len(category_data["colors"])))
        
        # Select sizes (2-6 sizes typically)
        num_sizes = random.choices([2, 3, 4, 5, 6], weights=[0.1, 0.2, 0.4, 0.2, 0.1])[0]
        sizes = random.sample(category_data["sizes"], min(num_sizes, len(category_data["sizes"])))
        
        # Generate price
        price_min, price_max = category_data["price_range"]
        price = round(random.uniform(price_min, price_max), 2)
        
        # Generate name and description
        name = self._generate_product_name(category, style, colors)
        description = self._generate_product_description(category, style, colors, name)
        image_url = self._generate_image_url(product_id, category, style)
        
        return Product(
            id=product_id,
            name=name,
            description=description,
            image_url=image_url,
            size=sorted(sizes),
            color=colors,
            style=style,
            price=price
        )
    
    def generate_catalog(self, num_products: int = 100, tenant_id: str = "default") -> List[Product]:
        """Generate a complete product catalog."""
        products = []
        categories = list(self.CLOTHING_CATEGORIES.keys())
        
        # Distribute products across categories
        products_per_category = num_products // len(categories)
        remaining_products = num_products % len(categories)
        
        product_counter = 1
        
        for i, category in enumerate(categories):
            # Add extra products to first few categories if there's a remainder
            category_count = products_per_category + (1 if i < remaining_products else 0)
            
            for _ in range(category_count):
                product_id = f"{tenant_id}_prod_{product_counter:03d}"
                product = self.generate_product(product_id, category)
                products.append(product)
                product_counter += 1
        
        return products
    
    def save_catalog_to_file(self, products: List[Product], file_path: str, tenant_id: str = "default") -> None:
        """Save product catalog to JSON file."""
        catalog_data = {
            "tenant_id": tenant_id,
            "products": [product.model_dump() for product in products],
            "metadata": {
                "total_products": len(products),
                "categories": list(set(p.style for p in products)),
                "generated_at": "2024-01-01T00:00:00Z"
            }
        }
        
        file_path = Path(file_path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(catalog_data, f, indent=2, ensure_ascii=False)


async def main():
    """Generate and save a complete product catalog."""
    print("Generating product catalog with 100 products...")
    
    # Initialize generator
    generator = ProductGenerator(base_image_url="https://example.com/images")
    
    # Generate catalog
    products = generator.generate_catalog(num_products=100, tenant_id="default")
    
    # Save to file
    catalog_path = Path(__file__).parent.parent.parent / "data" / "product_catalog.json"
    generator.save_catalog_to_file(products, str(catalog_path), "default")
    
    print(f"Generated {len(products)} products and saved to {catalog_path}")
    
    # Print some statistics
    styles = {}
    colors = {}
    for product in products:
        styles[product.style] = styles.get(product.style, 0) + 1
        for color in product.color:
            colors[color] = colors.get(color, 0) + 1
    
    print(f"\nProduct distribution by style:")
    for style, count in sorted(styles.items()):
        print(f"  {style}: {count}")
    
    print(f"\nTop 10 colors:")
    for color, count in sorted(colors.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"  {color}: {count}")


if __name__ == "__main__":
    asyncio.run(main())