#!/usr/bin/env python3
"""
Script to rebuild FAISS index with enhanced embeddings for better search accuracy.
"""

import asyncio
import sys
import os
import logging

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.enhanced_rag_service import EnhancedRAGService
from services.cache_service import cache_service
from init_demo_data import load_product_catalog

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def rebuild_enhanced_index():
    """Rebuild the index with enhanced embeddings."""
    try:
        print("🔄 Rebuilding FAISS index with enhanced embeddings...")
        
        # Load products
        print("📦 Loading product catalog...")
        products = load_product_catalog()
        print(f"✅ Loaded {len(products)} products")
        
        # Create enhanced RAG service - always use mock for demo
        print("⚠️  Using mock embedding service for demo")
        from services.mock_embedding_service import mock_embedding_service
        enhanced_rag = EnhancedRAGService(
            azure_openai_service=mock_embedding_service,
            cache_service=cache_service,
            faiss_base_path="./faiss"
        )
        
        # Start cache service
        cache_service.start_cleanup_task()
        
        # Rebuild index with enhanced embeddings
        print("🔧 Creating enhanced FAISS index...")
        await enhanced_rag.create_tenant_index(
            tenant_id="demo_tenant",
            products=products,
            force_rebuild=True
        )
        
        print("✅ Enhanced index created successfully!")
        
        # Test the enhanced search
        print("🔍 Testing enhanced search...")
        
        test_queries = [
            "shoes",
            "red dress",
            "running shoes",
            "boots",
            "sneakers"
        ]
        
        for query in test_queries:
            print(f"\n🔎 Testing query: '{query}'")
            matches = await enhanced_rag.search_products_with_category_filter(
                query=query,
                tenant_id="demo_tenant",
                top_k=5
            )
            
            if matches:
                print(f"   Found {len(matches)} results:")
                for i, match in enumerate(matches[:3], 1):
                    category = "unknown"
                    try:
                        index, metadata = await enhanced_rag.get_tenant_index("demo_tenant")
                        product_metadata = metadata.products_metadata.get(match.product.id)
                        if product_metadata:
                            category = product_metadata.get('category', 'unknown')
                    except:
                        pass
                    
                    print(f"   {i}. {match.product.name[:50]}... (score: {match.score:.3f}, category: {category})")
            else:
                print("   No results found")
        
        print("\n🎉 Enhanced index rebuild completed successfully!")
        
    except Exception as e:
        print(f"❌ Error rebuilding enhanced index: {e}")
        logger.error(f"Enhanced index rebuild failed: {e}", exc_info=True)
        return False
    finally:
        # Stop cache service
        await cache_service.stop_cleanup_task()
    
    return True


if __name__ == "__main__":
    success = asyncio.run(rebuild_enhanced_index())
    sys.exit(0 if success else 1)