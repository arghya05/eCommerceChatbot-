#!/usr/bin/env python3
"""
Example script demonstrating the usage of OpenRouterService and AzureOpenAIService.

This script shows how to:
1. Initialize both services with configuration
2. Generate embeddings using Azure OpenAI
3. Use OpenRouter for LLM responses
4. Handle errors and retries

Note: This is for demonstration purposes only. In production, these services
would be integrated into the FastAPI application and used by the LangGraph orchestrator.
"""

import asyncio
import os
from typing import List
from dotenv import load_dotenv

from services.openrouter_service import OpenRouterService, RetryConfig
from services.azure_openai_service import AzureOpenAIService

# Load environment variables
load_dotenv()


async def demonstrate_azure_openai_service():
    """Demonstrate Azure OpenAI service for embeddings."""
    print("=== Azure OpenAI Service Demo ===")
    
    # Initialize service
    azure_service = AzureOpenAIService(
        api_key=os.getenv("AZURE_OPENAI_API_KEY", "demo-key"),
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", "https://demo.openai.azure.com"),
        model=os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        retry_config=RetryConfig(max_retries=2, base_delay=0.5)
    )
    
    try:
        # Validate configuration
        print("Validating Azure OpenAI configuration...")
        config_result = await azure_service.validate_configuration()
        print(f"Configuration valid: {config_result['valid']}")
        if config_result['issues']:
            print(f"Issues: {config_result['issues']}")
        
        # Example texts for embedding
        texts = [
            "I'm looking for a red dress for a wedding",
            "Show me comfortable running shoes",
            "I need a laptop for programming",
            "Looking for organic skincare products"
        ]
        
        print(f"\nGenerating embeddings for {len(texts)} texts...")
        print("Texts:")
        for i, text in enumerate(texts, 1):
            print(f"  {i}. {text}")
        
        # Generate embeddings (this would fail in demo mode without real API keys)
        try:
            embeddings = await azure_service.generate_embeddings(texts)
            print(f"\nSuccessfully generated {len(embeddings)} embeddings")
            print(f"Embedding dimension: {len(embeddings[0]) if embeddings else 'N/A'}")
            
            # Show similarity between first two embeddings (cosine similarity)
            if len(embeddings) >= 2:
                import numpy as np
                emb1 = np.array(embeddings[0])
                emb2 = np.array(embeddings[1])
                similarity = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
                print(f"Similarity between first two texts: {similarity:.4f}")
                
        except Exception as e:
            print(f"Embedding generation failed (expected in demo): {e}")
        
        # Health check
        print("\nPerforming health check...")
        health = await azure_service.health_check()
        print(f"Health status: {health['status']}")
        
    finally:
        await azure_service.close()


async def demonstrate_openrouter_service():
    """Demonstrate OpenRouter service for LLM."""
    print("\n=== OpenRouter Service Demo ===")
    
    # Initialize service
    openrouter_service = OpenRouterService(
        api_key=os.getenv("OPENROUTER_API_KEY", "demo-key"),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        retry_config=RetryConfig(max_retries=2, base_delay=0.5)
    )
    
    try:
        # Health check
        print("Performing OpenRouter health check...")
        health = await openrouter_service.health_check()
        print(f"Health status: {health['status']}")
        
        # Example LLM conversation
        messages = [
            {"role": "system", "content": "You are a helpful e-commerce assistant."},
            {"role": "user", "content": "I'm looking for a comfortable pair of running shoes. What should I consider?"}
        ]
        
        print(f"\nGenerating LLM response for conversation...")
        print("Messages:")
        for msg in messages:
            print(f"  {msg['role']}: {msg['content']}")
        
        # Generate response (this would fail in demo mode without real API keys)
        try:
            print("\nLLM Response (streaming):")
            response_chunks = []
            async for chunk in openrouter_service.generate_response(messages, stream=True):
                print(chunk, end="", flush=True)
                response_chunks.append(chunk)
            
            print(f"\n\nTotal response length: {len(''.join(response_chunks))} characters")
            
        except Exception as e:
            print(f"LLM generation failed (expected in demo): {e}")
        
        # Example STT (would need actual audio data)
        print(f"\nSTT functionality available for audio processing")
        print("STT now handled by AssemblyAI service")
        
    finally:
        await openrouter_service.close()


async def demonstrate_assemblyai_service():
    """Demonstrate AssemblyAI service for STT."""
    print("\n=== AssemblyAI Service Demo ===")
    
    try:
        from services.assemblyai_service import assemblyai_service
        
        if not assemblyai_service:
            print("AssemblyAI service not available (API key not configured)")
            return
        
        print("AssemblyAI STT service initialized")
        
        # Health check
        health = await assemblyai_service.health_check()
        print(f"Health status: {health}")
        
        # Example STT (would need actual audio data)
        print("STT functionality available for audio processing")
        print("Supported formats: webm, mp3, wav, m4a, ogg, flac")
        
    except Exception as e:
        print(f"AssemblyAI service demo failed: {e}")


async def demonstrate_error_handling():
    """Demonstrate error handling and retry logic."""
    print("\n=== Error Handling Demo ===")
    
    # Create service with aggressive retry config for demo
    service = OpenRouterService(
        api_key="invalid-key",
        base_url="https://invalid-url.com",
        retry_config=RetryConfig(max_retries=1, base_delay=0.1, max_delay=1.0)
    )
    
    try:
        print("Testing error handling with invalid configuration...")
        
        # This should fail and demonstrate retry logic
        messages = [{"role": "user", "content": "Hello"}]
        async for chunk in service.generate_response(messages, stream=False):
            print(chunk)
            
    except Exception as e:
        print(f"Expected error caught: {type(e).__name__}: {e}")
    
    finally:
        await service.close()


async def main():
    """Main demonstration function."""
    print("External Service Integration Demo")
    print("=" * 50)
    print("This demo shows the OpenRouter and Azure OpenAI services.")
    print("Note: Actual API calls will fail without valid API keys.")
    print("=" * 50)
    
    # Run demonstrations
    await demonstrate_azure_openai_service()
    await demonstrate_openrouter_service()
    await demonstrate_assemblyai_service()
    await demonstrate_error_handling()
    
    print("\n" + "=" * 50)
    print("Demo completed!")
    print("\nTo use these services in production:")
    print("1. Set proper API keys in .env file")
    print("2. Initialize services in your FastAPI app")
    print("3. Use them in your LangGraph orchestration flow")
    print("4. Handle errors appropriately in your application")


if __name__ == "__main__":
    asyncio.run(main())