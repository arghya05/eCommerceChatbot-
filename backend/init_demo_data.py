#!/usr/bin/env python3
"""
Initialize demo data for the chatbot application.

This script loads the product catalog and creates a FAISS index for the demo tenant.
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import List

from models.product import Product
from services.rag_service import rag_service, RAGService
from services.azure_openai_service import azure_openai_service

logger = logging.getLogger(__name__)


def load_product_catalog() -> List[Product]:
    """Load products from the catalog JSON file."""
    catalog_path = Path(__file__).parent.parent / "data" / "product_catalog.json"
    
    if not catalog_path.exists():
        raise FileNotFoundError(f"Product catalog not found at {catalog_path}")
    
    with open(catalog_path, 'r') as f:
        catalog_data = json.load(f)
    
    products = []
    for product_data in catalog_data["products"]:
        # Convert to demo tenant products
        product_data["id"] = product_data["id"].replace("default_", "demo_")
        products.append(Product(**product_data))
    
    return products


async def initialize_demo_tenant():
    """Initialize the demo tenant with product data."""
    try:
        print("🔄 Loading product catalog...")
        products = load_product_catalog()
        print(f"✅ Loaded {len(products)} products")
        
        print("🔄 Creating FAISS index for demo tenant...")
        
        # Check if Azure OpenAI is available, fall back to mock if needed
        try:
            await rag_service.create_tenant_index("demo_tenant", products, force_rebuild=True)
            print("✅ FAISS index created successfully with Azure OpenAI")
        except Exception as azure_error:
            if "401" in str(azure_error) or "Access denied" in str(azure_error):
                print("⚠️  Azure OpenAI API not available, trying with mock embedding service...")
                
                # Try to use mock embedding service
                from services.mock_embedding_service import mock_embedding_service
                from services.cache_service import cache_service
                
                # Create a temporary RAG service with mock embeddings
                mock_rag_service = RAGService(
                    azure_openai_service=mock_embedding_service,
                    cache_service=cache_service,
                    faiss_base_path="./faiss"
                )
                
                await mock_rag_service.create_tenant_index("demo_tenant", products, force_rebuild=True)
                print("✅ FAISS index created successfully with mock embedding service")
                
                # Update the global rag_service to use mock
                import services.rag_service as rag_module
                rag_module.rag_service = mock_rag_service
                
                # Use the mock service for testing
                test_service = mock_rag_service
            else:
                raise azure_error
                
        # Use the appropriate service for testing
        if 'test_service' in locals():
            test_rag_service = test_service
        else:
            test_rag_service = rag_service
        
        # Test the index
        print("🔄 Testing search functionality...")
        matches = await test_rag_service.search_products("red dress", "demo_tenant", top_k=3)
        print(f"✅ Search test successful - found {len(matches)} matches")
        
        if matches:
            print("📋 Sample search results:")
            for i, match in enumerate(matches[:3], 1):
                print(f"  {i}. {match.product.name} (score: {match.score:.3f})")
        
        print("🎉 Demo tenant initialization completed successfully!")
        
    except Exception as e:
        print(f"❌ Error initializing demo tenant: {e}")
        logger.error(f"Demo tenant initialization failed: {e}", exc_info=True)
        raise


async def main():
    """Main function."""
    print("🚀 Initializing demo data for E-commerce Chatbot...")
    
    # Check if Azure OpenAI service is available
    try:
        health = await azure_openai_service.health_check()
        if health["status"] != "healthy":
            print("⚠️  Warning: Azure OpenAI service is not healthy, but continuing with demo setup")
    except Exception as e:
        print(f"⚠️  Warning: Could not check Azure OpenAI service health: {e}")
    
    await initialize_demo_tenant()


if __name__ == "__main__":
    # Set up basic logging
    logging.basicConfig(level=logging.INFO)
    
    # Run the initialization
    asyncio.run(main())