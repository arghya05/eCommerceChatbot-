"""
Example usage of the RAG service with tenant-isolated FAISS indexes.
"""

import asyncio
import os
from typing import List

from services.azure_openai_service import AzureOpenAIService
from services.rag_service import RAGService
from models.product import Product


async def main():
    """Example usage of RAG service."""
    
    # Initialize Azure OpenAI service
    azure_service = AzureOpenAIService(
        api_key=os.getenv("AZURE_OPENAI_API_KEY", "dummy-key"),
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", "https://dummy.openai.azure.com"),
        model=os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    )
    
    # Initialize RAG service
    rag_service = RAGService(
        azure_openai_service=azure_service,
        faiss_base_path="./faiss_demo",
        max_cached_indexes=5
    )
    
    # Sample products for different tenants
    tenant_a_products = [
        Product(
            id="prod_a1",
            name="Red Evening Dress",
            description="Elegant red dress perfect for special occasions and formal events",
            image_url="https://example.com/red-dress.jpg",
            size=["XS", "S", "M", "L", "XL"],
            color=["Red", "Burgundy"],
            style="Evening",
            price=299.99
        ),
        Product(
            id="prod_a2",
            name="Black Cocktail Dress",
            description="Sophisticated black dress ideal for cocktail parties",
            image_url="https://example.com/black-dress.jpg",
            size=["S", "M", "L"],
            color=["Black"],
            style="Cocktail",
            price=199.99
        )
    ]
    
    tenant_b_products = [
        Product(
            id="prod_b1",
            name="Blue Casual Shirt",
            description="Comfortable blue cotton shirt for everyday wear",
            image_url="https://example.com/blue-shirt.jpg",
            size=["M", "L", "XL"],
            color=["Blue", "Navy"],
            style="Casual",
            price=49.99
        ),
        Product(
            id="prod_b2",
            name="White Business Shirt",
            description="Professional white shirt perfect for office wear",
            image_url="https://example.com/white-shirt.jpg",
            size=["S", "M", "L", "XL"],
            color=["White"],
            style="Business",
            price=79.99
        )
    ]
    
    try:
        print("=== RAG Service Demo ===\n")
        
        # Create indexes for different tenants
        print("1. Creating tenant indexes...")
        await rag_service.create_tenant_index("tenant_a", tenant_a_products)
        await rag_service.create_tenant_index("tenant_b", tenant_b_products)
        print("✓ Indexes created successfully\n")
        
        # List all tenant indexes
        print("2. Listing tenant indexes...")
        tenants = await rag_service.list_tenant_indexes()
        print(f"✓ Found tenants: {tenants}\n")
        
        # Get tenant statistics
        print("3. Getting tenant statistics...")
        for tenant_id in tenants:
            stats = await rag_service.get_tenant_stats(tenant_id)
            print(f"✓ Tenant {tenant_id}: {stats['index_size']} products, "
                  f"dimension: {stats['embedding_dimension']}")
        print()
        
        # Search products for tenant A
        print("4. Searching products for tenant A...")
        query = "red dress for formal event"
        matches_a = await rag_service.search_products(query, "tenant_a", top_k=3)
        print(f"✓ Query: '{query}'")
        print(f"✓ Found {len(matches_a)} matches for tenant A:")
        for match in matches_a:
            print(f"  - {match.product.name} (score: {match.score:.3f})")
        print()
        
        # Search products for tenant B
        print("5. Searching products for tenant B...")
        query = "blue shirt casual"
        matches_b = await rag_service.search_products(query, "tenant_b", top_k=3)
        print(f"✓ Query: '{query}'")
        print(f"✓ Found {len(matches_b)} matches for tenant B:")
        for match in matches_b:
            print(f"  - {match.product.name} (score: {match.score:.3f})")
        print()
        
        # Demonstrate tenant isolation
        print("6. Demonstrating tenant isolation...")
        validation = await rag_service.validate_tenant_isolation("tenant_a", "tenant_b")
        print(f"✓ Tenant isolation: {'PASS' if validation['isolated'] else 'FAIL'}")
        if validation['issues']:
            print(f"  Issues: {validation['issues']}")
        print()
        
        # Health check
        print("7. Performing health check...")
        health = await rag_service.health_check()
        print(f"✓ RAG service status: {health['status']}")
        print(f"✓ Tenant count: {health['tenant_count']}")
        print(f"✓ Cached indexes: {health['cached_indexes']}")
        print()
        
        print("=== Demo completed successfully! ===")
        
    except Exception as e:
        print(f"❌ Error during demo: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Cleanup
        await azure_service.close()


if __name__ == "__main__":
    asyncio.run(main())