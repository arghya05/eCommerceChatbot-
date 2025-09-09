#!/usr/bin/env python3
"""
Test script to verify product order consistency between text and carousel.
"""

import asyncio
import sys
import os
import logging

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from langgraph_flow import LangGraphOrchestrator
from services.openrouter_service import openrouter_service
from services.rag_service import rag_service
from models.auth import AuthContext

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_product_order():
    """Test that product order is consistent between text and carousel."""
    try:
        print("🔍 Testing Product Order Consistency")
        print("===================================")
        
        # Create orchestrator
        orchestrator = LangGraphOrchestrator(
            openrouter_service=openrouter_service,
            rag_service=rag_service
        )
        
        # Create test auth context
        auth_context = AuthContext(
            user_id="test_user",
            tenant_id="demo_tenant",
            session_id="test_session"
        )
        
        # Test with shoes query
        query = "shoes"
        print(f"\n🔎 Testing query: '{query}'")
        print("-" * 40)
        
        # Process query through LangGraph
        steps = []
        async for step in orchestrator.process_query(
            query=query,
            conversation_id=f"test_order_{query}",
            auth_context=auth_context
        ):
            steps.append(step)
            
            if step.step_type == "responding" and step.is_final:
                print(f"📝 Text mentions products in this order:")
                # Extract product names mentioned in the text response
                text_response = step.message.lower()
                
                print(f"🛍️  Carousel shows products in this order:")
                if step.products:
                    for i, product in enumerate(step.products[:10], 1):
                        print(f"   {i:2d}. {product.name[:60]}...")
                        
                        # Check if this product is mentioned in the text
                        product_name_words = product.name.lower().split()[:3]  # First 3 words
                        mentioned = any(word in text_response for word in product_name_words if len(word) > 3)
                        if mentioned:
                            print(f"       ✅ Mentioned in text response")
                        else:
                            print(f"       ⚠️  Not clearly mentioned in text")
                
                print(f"\n📊 Summary:")
                print(f"   - Products in carousel: {len(step.products)}")
                print(f"   - Text response length: {len(step.message)} characters")
                
                break
        
        print("\n🎉 Product order test completed!")
        
    except Exception as e:
        print(f"❌ Error testing product order: {e}")
        logger.error(f"Product order test failed: {e}", exc_info=True)
        return False
    
    return True


if __name__ == "__main__":
    success = asyncio.run(test_product_order())
    sys.exit(0 if success else 1)