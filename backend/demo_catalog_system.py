#!/usr/bin/env python3
"""
Demonstration of the Product Catalog Management System.

This script showcases the key features of the catalog system:
- Product generation
- Catalog loading and validation
- Search and ranking algorithms
- Performance characteristics
"""

import json
import time
from pathlib import Path
from typing import List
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


def load_catalog() -> List[Product]:
    """Load the product catalog."""
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    
    return [Product(**p) for p in catalog_data["products"]]


def advanced_search(query: str, products: List[Product], top_k: int = 5) -> List[tuple]:
    """Advanced search with scoring and ranking."""
    query_lower = query.lower()
    query_terms = set(query_lower.split())
    
    scored_products = []
    
    for product in products:
        score = 0.0
        reasoning_parts = []
        
        # Exact name match (highest weight)
        name_terms = set(product.name.lower().split())
        name_matches = len(query_terms.intersection(name_terms))
        if name_matches > 0:
            name_score = (name_matches / len(query_terms)) * 0.4
            score += name_score
            reasoning_parts.append(f"name match ({name_matches} terms)")
        
        # Description match
        desc_terms = set(product.description.lower().split())
        desc_matches = len(query_terms.intersection(desc_terms))
        if desc_matches > 0:
            desc_score = (desc_matches / len(query_terms)) * 0.3
            score += desc_score
            reasoning_parts.append(f"description match ({desc_matches} terms)")
        
        # Style match
        if product.style.lower() in query_lower:
            score += 0.2
            reasoning_parts.append("style match")
        
        # Color match
        for color in product.color:
            if color.lower() in query_lower:
                score += 0.1
                reasoning_parts.append(f"color match ({color})")
                break
        
        # Boost for exact phrase matches
        product_text = f"{product.name} {product.description}".lower()
        if query_lower in product_text:
            score += 0.15
            reasoning_parts.append("exact phrase match")
        
        if score > 0:
            reasoning = ", ".join(reasoning_parts)
            scored_products.append((product, score, reasoning))
    
    # Sort by score (descending) and return top results
    scored_products.sort(key=lambda x: x[1], reverse=True)
    return scored_products[:top_k]


def demonstrate_search_scenarios():
    """Demonstrate various search scenarios."""
    print("🔍 SEARCH DEMONSTRATION")
    print("=" * 60)
    
    products = load_catalog()
    print(f"Loaded catalog with {len(products)} products\n")
    
    # Define test scenarios
    search_scenarios = [
        {
            "query": "red evening dress",
            "description": "Specific item with color and style"
        },
        {
            "query": "casual wear",
            "description": "General category search"
        },
        {
            "query": "black leather",
            "description": "Material and color combination"
        },
        {
            "query": "summer clothing",
            "description": "Seasonal category"
        },
        {
            "query": "business professional",
            "description": "Occasion-based search"
        },
        {
            "query": "comfortable shoes",
            "description": "Feature-based search"
        }
    ]
    
    for scenario in search_scenarios:
        query = scenario["query"]
        description = scenario["description"]
        
        print(f"Query: '{query}' ({description})")
        print("-" * 40)
        
        start_time = time.time()
        results = advanced_search(query, products, top_k=3)
        search_time = time.time() - start_time
        
        if results:
            for i, (product, score, reasoning) in enumerate(results, 1):
                print(f"{i}. {product.name}")
                print(f"   Style: {product.style} | Colors: {', '.join(product.color)} | Price: ${product.price:.2f}")
                print(f"   Score: {score:.3f} | Reasoning: {reasoning}")
                print()
        else:
            print("No results found.\n")
        
        print(f"Search completed in {search_time:.4f}s")
        print("=" * 60)
        print()


def demonstrate_catalog_analytics():
    """Demonstrate catalog analytics and insights."""
    print("📊 CATALOG ANALYTICS")
    print("=" * 60)
    
    products = load_catalog()
    
    # Style analysis
    style_counts = {}
    for product in products:
        style_counts[product.style] = style_counts.get(product.style, 0) + 1
    
    print("Product Distribution by Style:")
    print("-" * 30)
    for style, count in sorted(style_counts.items(), key=lambda x: x[1], reverse=True):
        percentage = (count / len(products)) * 100
        bar = "█" * (count // 2)  # Simple bar chart
        print(f"{style:15} {count:3d} ({percentage:4.1f}%) {bar}")
    
    print()
    
    # Price analysis
    prices = [p.price for p in products]
    price_stats = {
        "min": min(prices),
        "max": max(prices),
        "avg": sum(prices) / len(prices),
        "median": sorted(prices)[len(prices) // 2]
    }
    
    print("Price Analysis:")
    print("-" * 15)
    print(f"Minimum:  ${price_stats['min']:7.2f}")
    print(f"Maximum:  ${price_stats['max']:7.2f}")
    print(f"Average:  ${price_stats['avg']:7.2f}")
    print(f"Median:   ${price_stats['median']:7.2f}")
    
    # Price distribution
    price_ranges = [
        ("Under $50", lambda p: p < 50),
        ("$50-$100", lambda p: 50 <= p < 100),
        ("$100-$200", lambda p: 100 <= p < 200),
        ("Over $200", lambda p: p >= 200)
    ]
    
    print("\nPrice Distribution:")
    print("-" * 18)
    for range_name, condition in price_ranges:
        count = sum(1 for p in prices if condition(p))
        percentage = (count / len(prices)) * 100
        bar = "█" * (count // 3)
        print(f"{range_name:12} {count:3d} ({percentage:4.1f}%) {bar}")
    
    print()
    
    # Color popularity
    color_counts = {}
    for product in products:
        for color in product.color:
            color_counts[color] = color_counts.get(color, 0) + 1
    
    print("Most Popular Colors:")
    print("-" * 20)
    top_colors = sorted(color_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    for color, count in top_colors:
        percentage = (count / sum(color_counts.values())) * 100
        print(f"{color:12} {count:3d} ({percentage:4.1f}%)")
    
    print("\n" + "=" * 60)
    print()


def demonstrate_product_recommendations():
    """Demonstrate product recommendation logic."""
    print("💡 PRODUCT RECOMMENDATIONS")
    print("=" * 60)
    
    products = load_catalog()
    
    # Select a few products to demonstrate recommendations for
    demo_products = [
        next(p for p in products if "Evening" in p.style),
        next(p for p in products if "Casual" in p.style),
        next(p for p in products if "Business" in p.style)
    ]
    
    for demo_product in demo_products:
        print(f"Recommendations for: {demo_product.name}")
        print(f"Style: {demo_product.style} | Colors: {', '.join(demo_product.color)} | Price: ${demo_product.price:.2f}")
        print("-" * 50)
        
        # Create recommendation query based on product attributes
        rec_query = f"{demo_product.style} {' '.join(demo_product.color[:2])}"
        
        # Get recommendations (excluding the original product)
        results = advanced_search(rec_query, products, top_k=6)
        recommendations = [r for r in results if r[0].id != demo_product.id][:3]
        
        if recommendations:
            for i, (product, score, reasoning) in enumerate(recommendations, 1):
                print(f"{i}. {product.name}")
                print(f"   Style: {product.style} | Colors: {', '.join(product.color)} | Price: ${product.price:.2f}")
                print(f"   Similarity: {score:.3f} | Why: {reasoning}")
                print()
        else:
            print("No similar products found.\n")
        
        print("=" * 60)
        print()


def demonstrate_performance():
    """Demonstrate performance characteristics."""
    print("⚡ PERFORMANCE DEMONSTRATION")
    print("=" * 60)
    
    products = load_catalog()
    
    # Test various operations
    operations = [
        ("Catalog loading", lambda: load_catalog()),
        ("Simple search", lambda: advanced_search("dress", products, top_k=10)),
        ("Complex search", lambda: advanced_search("elegant red evening dress", products, top_k=10)),
        ("Style filtering", lambda: [p for p in products if p.style == "Evening"]),
        ("Price filtering", lambda: [p for p in products if 50 <= p.price <= 150]),
        ("Color filtering", lambda: [p for p in products if "Black" in p.color])
    ]
    
    print("Operation Performance:")
    print("-" * 25)
    
    for operation_name, operation_func in operations:
        # Warm up
        operation_func()
        
        # Benchmark
        iterations = 100
        start_time = time.time()
        
        for _ in range(iterations):
            result = operation_func()
        
        total_time = time.time() - start_time
        avg_time = total_time / iterations
        
        print(f"{operation_name:20} {avg_time*1000:6.2f}ms avg ({iterations} iterations)")
    
    print()
    
    # Memory usage estimation
    import sys
    
    catalog_size = sum(sys.getsizeof(p.model_dump()) for p in products)
    print(f"Estimated memory usage: ~{catalog_size // 1024}KB for {len(products)} products")
    print(f"Average per product: ~{catalog_size // len(products)}bytes")
    
    print("\n" + "=" * 60)
    print()


def main():
    """Run the complete demonstration."""
    print("🛍️  PRODUCT CATALOG MANAGEMENT SYSTEM DEMO")
    print("=" * 60)
    print("This demonstration showcases the key features of our")
    print("e-commerce product catalog management system.")
    print("=" * 60)
    print()
    
    try:
        demonstrate_search_scenarios()
        demonstrate_catalog_analytics()
        demonstrate_product_recommendations()
        demonstrate_performance()
        
        print("🎉 DEMONSTRATION COMPLETE!")
        print("=" * 60)
        print("Key Features Demonstrated:")
        print("✓ Advanced search with scoring and ranking")
        print("✓ Comprehensive catalog analytics")
        print("✓ Intelligent product recommendations")
        print("✓ High-performance operations")
        print("✓ Rich product data with 100+ items")
        print("✓ Multiple categories and attributes")
        print()
        print("The catalog system is ready for integration with:")
        print("• RAG service for semantic search")
        print("• FAISS vector indexing")
        print("• Azure OpenAI embeddings")
        print("• Real-time chat interface")
        print("• Multi-tenant architecture")
        
    except Exception as e:
        print(f"❌ Demo failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()