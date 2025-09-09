"""
Product-related data models for catalog and search results.
"""
from pydantic import BaseModel, Field
from typing import List, Optional


class Product(BaseModel):
    """Product data model representing items in the catalog."""
    id: str = Field(..., description="Unique identifier for the product")
    name: str = Field(..., description="Product name")
    description: str = Field(..., description="Product description")
    image_url: str = Field(..., description="URL to product image")
    size: List[str] = Field(..., description="Available sizes")
    color: List[str] = Field(..., description="Available colors")
    style: str = Field(..., description="Product style category")
    price: Optional[float] = Field(None, description="Product price")
    relevance_score: Optional[float] = Field(None, description="Relevance score from search")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "prod_123",
                "name": "Elegant Red Evening Dress",
                "description": "A stunning red dress perfect for special occasions and formal events",
                "image_url": "https://example.com/images/red-evening-dress.jpg",
                "size": ["XS", "S", "M", "L", "XL"],
                "color": ["Red", "Burgundy"],
                "style": "Evening",
                "price": 299.99,
                "relevance_score": 0.95
            }
        }


class ProductMatch(BaseModel):
    """Product match result from RAG search with scoring information."""
    product: Product = Field(..., description="The matched product")
    score: float = Field(..., description="Similarity score from vector search")
    reasoning: Optional[str] = Field(None, description="Explanation for why this product was recommended")
    
    class Config:
        json_schema_extra = {
            "example": {
                "product": {
                    "id": "prod_123",
                    "name": "Elegant Red Evening Dress",
                    "description": "A stunning red dress perfect for special occasions",
                    "image_url": "https://example.com/dress.jpg",
                    "size": ["S", "M", "L"],
                    "color": ["Red"],
                    "style": "Evening",
                    "price": 299.99
                },
                "score": 0.87,
                "reasoning": "This dress matches your request for a red dress suitable for weddings and formal events"
            }
        }


class ProductCatalog(BaseModel):
    """Container for product catalog data."""
    products: List[Product] = Field(..., description="List of products in the catalog")
    tenant_id: str = Field(..., description="Tenant ID this catalog belongs to")
    last_updated: Optional[str] = Field(None, description="Last update timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "products": [
                    {
                        "id": "prod_123",
                        "name": "Elegant Red Evening Dress",
                        "description": "A stunning red dress perfect for special occasions",
                        "image_url": "https://example.com/dress.jpg",
                        "size": ["S", "M", "L"],
                        "color": ["Red"],
                        "style": "Evening",
                        "price": 299.99
                    }
                ],
                "tenant_id": "tenant_abc",
                "last_updated": "2024-01-01T00:00:00Z"
            }
        }