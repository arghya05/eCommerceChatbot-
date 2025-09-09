"""
Product catalog management system.

This module provides functionality for managing product catalogs, including:
- Loading product data from JSON files
- Building FAISS indexes for semantic search
- Product search and ranking algorithms
- Catalog validation and management
"""

from .catalog_service import CatalogService
from .product_generator import ProductGenerator

__all__ = ["CatalogService", "ProductGenerator"]