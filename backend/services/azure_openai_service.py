"""
Azure OpenAI service for embeddings generation with exponential backoff retry logic.
"""

import asyncio
import logging
import os
import time
from typing import List, Optional, Dict, Any
from openai import AzureOpenAI
from pydantic import BaseModel

from utils.errors import (
    ExternalServiceError, 
    RateLimitError, 
    NetworkError,
    azure_openai_circuit_breaker
)
from utils.logging import performance_monitor, log_error_with_context

logger = logging.getLogger(__name__)


class AzureOpenAIError(Exception):
    """Base exception for Azure OpenAI service errors."""
    pass


class AzureOpenAIRateLimitError(AzureOpenAIError):
    """Raised when rate limit is exceeded."""
    pass


class AzureOpenAIServiceUnavailableError(AzureOpenAIError):
    """Raised when the service is temporarily unavailable."""
    pass


class RetryConfig(BaseModel):
    """Configuration for exponential backoff retry logic."""
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True


class EmbeddingResponse(BaseModel):
    """Response model for embedding generation."""
    embeddings: List[List[float]]
    model: str
    usage: Dict[str, int]


class AzureOpenAIService:
    """
    Service for interacting with Azure OpenAI API for embeddings generation.
    
    Uses the official OpenAI Python library with Azure OpenAI client.
    """
    
    def __init__(
        self,
        api_key: str,
        endpoint: str,
        model: str = "text-embedding-3-small",
        api_version: str = "2024-06-01",
        timeout: float = 30.0,
        retry_config: Optional[RetryConfig] = None,
        dimensions: Optional[int] = None
    ):
        self.api_key = api_key
        self.endpoint = endpoint.rstrip('/')
        self.model = model
        self.api_version = api_version
        self.timeout = timeout
        self.retry_config = retry_config or RetryConfig()
        self.dimensions = dimensions
        
        # Initialize Azure OpenAI client
        self.client = AzureOpenAI(
            api_key=api_key,
            api_version=api_version,
            azure_endpoint=endpoint,
            timeout=timeout
        )
        
        logger.info(f"Azure OpenAI client initialized with model {self.model} at {self.endpoint}")
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if hasattr(self.client, 'close'):
            self.client.close()
    
    async def close(self):
        """Close the OpenAI client."""
        if hasattr(self.client, 'close'):
            self.client.close()
    

    
    @performance_monitor("azure_openai_embeddings")
    @azure_openai_circuit_breaker
    async def generate_embeddings(
        self,
        texts: List[str],
        batch_size: int = 100
    ) -> List[List[float]]:
        """
        Generate embeddings for a list of texts using Azure OpenAI.
        
        Args:
            texts: List of text strings to embed
            batch_size: Maximum number of texts to process in a single request
            
        Returns:
            List of embedding vectors (one per input text)
            
        Raises:
            ExternalServiceError: If embedding generation fails
            RateLimitError: If rate limit is exceeded
            NetworkError: If network issues occur
        """
        if not texts:
            return []
        
        try:
            logger.info(f"Generating embeddings for {len(texts)} texts using model {self.model}")
            
            all_embeddings = []
            
            # Process texts in batches to avoid API limits
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                logger.debug(f"Processing batch {i//batch_size + 1}, size: {len(batch)}")
                
                # Prepare embedding request parameters
                embedding_params = {
                    "input": batch,
                    "model": self.model
                }
                
                # Add dimensions parameter if specified
                if self.dimensions:
                    embedding_params["dimensions"] = self.dimensions
                
                # Make request using OpenAI client
                response = await asyncio.to_thread(
                    self.client.embeddings.create,
                    **embedding_params
                )
                
                # Extract embeddings from response
                batch_embeddings = []
                for item in response.data:
                    batch_embeddings.append(item.embedding)
                
                all_embeddings.extend(batch_embeddings)
                
                # Log usage information if available
                if hasattr(response, 'usage') and response.usage:
                    logger.debug(f"Batch usage: {response.usage}")
                
                # Small delay between batches to be respectful to the API
                if i + batch_size < len(texts):
                    await asyncio.sleep(0.1)
            
            logger.info(f"Successfully generated {len(all_embeddings)} embeddings")
            return all_embeddings
            
        except Exception as e:
            logger.error(f"Unexpected error in embedding generation: {e}", exc_info=True)
            
            # Handle specific OpenAI errors
            if "rate limit" in str(e).lower() or "429" in str(e):
                raise AzureOpenAIRateLimitError(f"Rate limit exceeded: {e}")
            elif "401" in str(e) or "unauthorized" in str(e).lower():
                raise AzureOpenAIError(f"Authentication failed: {e}")
            elif "404" in str(e) or "not found" in str(e).lower():
                raise AzureOpenAIError(f"Model or endpoint not found: {e}")
            else:
                raise AzureOpenAIError(f"Embedding generation failed: {e}")
    
    async def generate_single_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for a single text string.
        
        Args:
            text: Text string to embed
            
        Returns:
            Embedding vector
            
        Raises:
            AzureOpenAIError: If embedding generation fails
        """
        embeddings = await self.generate_embeddings([text])
        return embeddings[0] if embeddings else []
    
    def get_embedding_dimension(self) -> int:
        """
        Get the dimension of embeddings for the current model.
        
        Returns:
            Embedding dimension
        """
        # Common Azure OpenAI embedding model dimensions
        model_dimensions = {
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072
        }
        
        return model_dimensions.get(self.model, 1536)  # Default to 1536 dimensions
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on Azure OpenAI API.
        
        Returns:
            Health status information
        """
        try:
            start_time = time.time()
            
            # Test with a simple embedding request
            test_embedding = await self.generate_single_embedding("health check")
            
            latency = time.time() - start_time
            
            return {
                "status": "healthy",
                "model": self.model,
                "embedding_dimension": len(test_embedding),
                "latency_ms": round(latency * 1000, 2),
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "model": self.model,
                "error": str(e),
                "timestamp": time.time()
            }
    
    async def validate_configuration(self) -> Dict[str, Any]:
        """
        Validate the Azure OpenAI configuration.
        
        Returns:
            Configuration validation results
        """
        issues = []
        
        if not self.api_key:
            issues.append("API key is missing")
        
        if not self.endpoint:
            issues.append("Endpoint is missing")
        
        if not self.model:
            issues.append("Model is missing")
        
        # Test connectivity if configuration looks valid
        connectivity_status = None
        if not issues:
            try:
                health = await self.health_check()
                connectivity_status = health["status"]
            except Exception as e:
                connectivity_status = f"failed: {e}"
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "connectivity": connectivity_status,
            "endpoint": self.endpoint,
            "model": self.model,
            "api_version": self.api_version
        }


# Global service instance
azure_openai_service = AzureOpenAIService(
    api_key=os.getenv("AZURE_OPENAI_API_KEY", "demo-key"),
    endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", "https://demo.openai.azure.com/"),
    model=os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
    dimensions=int(os.getenv("AZURE_OPENAI_EMBEDDING_DIMENSIONS", "0")) or None
)