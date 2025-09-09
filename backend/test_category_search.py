#!/usr/bin/env python3
"""
Test script to verify category-specific search accuracy.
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


async def test_category_search():
    """Test category-specific search functionality."""
    try:
        print("🔍 Testing Category-Specific Search")
        print("==================================")
        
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
        
        # Test queries
        test_queries = [
            "shoes",
            "running shoes", 
            "boots",
            "red dress",
            "clothing"
        ]
        
        for query in test_queries:
            print(f"\n🔎 Testing: '{query}'")
            print("-" * 40)
            
            # Process query through LangGraph
            steps = []
            async for step in orchestrator.process_query(
                query=query,
                conversation_id=f"test_{query.replace(' ', '_')}",
                auth_context=auth_context
            ):
                steps.append(step)
                print(f"  Step: {step.step_type} - {step.message[:100]}...")
                
                if step.products:
                    print(f"  Products returned: {len(step.products)}")
                    for i, product in enumerate(step.products[:3], 1):
                        print(f"    {i}. {product.name[:60]}...")
                
                if step.is_final:
                    break
            
            # Summary
            final_step = steps[-1] if steps else None
            if final_step and final_step.products:
                print(f"  ✅ Final result: {len(final_step.products)} products")
                
                # Check if results are category-appropriate
                if query.lower() in ['shoes', 'running shoes', 'boots']:
                    shoe_keywords = ['shoe', 'boot', 'sneaker', 'sandal', 'slipper', 'pump', 'heel']
                    relevant_count = 0
                    for product in final_step.products:
                        product_text = f"{product.name} {product.description}".lower()
                        if any(keyword in product_text for keyword in shoe_keywords):
                            relevant_count += 1
                    
                    accuracy = (relevant_count / len(final_step.products)) * 100 if final_step.products else 0
                    print(f"  📊 Shoe relevance: {relevant_count}/{len(final_step.products)} ({accuracy:.1f}%)")
                    
                elif 'dress' in query.lower():
                    clothing_keywords = ['dress', 'shirt', 'top', 'blouse', 'sweater', 'jacket']
                    relevant_count = 0
                    for product in final_step.products:
                        product_text = f"{product.name} {product.description}".lower()
                        if any(keyword in product_text for keyword in clothing_keywords):
                            relevant_count += 1
                    
                    accuracy = (relevant_count / len(final_step.products)) * 100 if final_step.products else 0
                    print(f"  📊 Clothing relevance: {relevant_count}/{len(final_step.products)} ({accuracy:.1f}%)")
            else:
                print(f"  ❌ No products returned")
        
        print("\n🎉 Category search testing completed!")
        
    except Exception as e:
        print(f"❌ Error testing category search: {e}")
        logger.error(f"Category search test failed: {e}", exc_info=True)
        return False
    
    return True


if __name__ == "__main__":
    success = asyncio.run(test_category_search())
    sys.exit(0 if success else 1)