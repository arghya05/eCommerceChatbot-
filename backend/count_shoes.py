#!/usr/bin/env python3
"""
Count actual shoe products in the catalog.
"""

import sys
import os
import json

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def count_shoe_products():
    """Count shoe products in the catalog."""
    catalog_path = "data/product_catalog.json"
    
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    
    shoe_keywords = [
        'shoe', 'shoes', 'boot', 'boots', 'sneaker', 'sneakers', 
        'sandal', 'sandals', 'slipper', 'slippers', 'pump', 'pumps',
        'heel', 'heels', 'loafer', 'loafers', 'oxford', 'oxfords',
        'moccasin', 'moccasins', 'bootie', 'booties'
    ]
    
    shoe_products = []
    
    for product in catalog_data["products"]:
        name = product.get("name", "").lower()
        description = product.get("description", "").lower()
        
        # Check if any shoe keyword is in name or description
        if any(keyword in name or keyword in description for keyword in shoe_keywords):
            shoe_products.append({
                "id": product["id"],
                "name": product["name"],
                "match_reason": "keyword match"
            })
    
    print(f"Found {len(shoe_products)} shoe-related products out of {len(catalog_data['products'])} total products")
    print("\nShoe products found:")
    for i, product in enumerate(shoe_products[:20], 1):  # Show first 20
        print(f"{i:2d}. {product['name'][:80]}...")
    
    if len(shoe_products) > 20:
        print(f"... and {len(shoe_products) - 20} more")
    
    return len(shoe_products)

if __name__ == "__main__":
    count_shoe_products()