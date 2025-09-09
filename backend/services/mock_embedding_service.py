"""
Mock embedding service for demo purposes when Azure OpenAI is not available.
"""

import hashlib
import logging
from typing import List, Dict, Any
import numpy as np

logger = logging.getLogger(__name__)


class MockEmbeddingService:
    """
    Mock embedding service that generates deterministic embeddings for demo purposes.
    
    This service creates consistent embeddings based on text content hashing,
    allowing the application to work without external API dependencies.
    """
    
    def __init__(self, embedding_dimension: int = 1536):
        """
        Initialize mock embedding service.
        
        Args:
            embedding_dimension: Dimension of the embedding vectors
        """
        self.embedding_dimension = embedding_dimension
        self.model = "mock-embedding-model"
        logger.info(f"MockEmbeddingService initialized with dimension {embedding_dimension}")
    
    def get_embedding_dimension(self) -> int:
        """Get the embedding dimension."""
        return self.embedding_dimension
    
    async def generate_single_embedding(self, text: str) -> List[float]:
        """
        Generate a single embedding for the given text.
        
        Args:
            text: Input text
            
        Returns:
            Embedding vector as list of floats
        """
        return self._generate_deterministic_embedding(text)
    
    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of input texts
            
        Returns:
            List of embedding vectors
        """
        logger.info(f"Generating mock embeddings for {len(texts)} texts")
        return [self._generate_deterministic_embedding(text) for text in texts]
    
    def _generate_deterministic_embedding(self, text: str) -> List[float]:
        """
        Generate a deterministic embedding based on text content.
        
        This creates embeddings that are:
        1. Deterministic - same text always produces same embedding
        2. Somewhat meaningful - similar texts produce similar embeddings
        3. Normalized - suitable for cosine similarity
        
        Args:
            text: Input text
            
        Returns:
            Embedding vector as list of floats
        """
        # Create a base hash from the text
        text_hash = hashlib.md5(text.lower().encode()).hexdigest()
        
        # Convert hash to seed for reproducible randomness
        seed = int(text_hash[:8], 16)
        np.random.seed(seed)
        
        # Generate base embedding
        embedding = np.random.normal(0, 1, self.embedding_dimension)
        
        # Add some semantic meaning based on keywords
        semantic_boost = self._get_semantic_boost(text.lower())
        embedding[:len(semantic_boost)] += semantic_boost
        
        # Normalize the embedding for cosine similarity
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        
        return embedding.tolist()
    
    def _get_semantic_boost(self, text: str) -> List[float]:
        """
        Add semantic meaning to embeddings based on keywords.
        
        This helps similar products have similar embeddings.
        
        Args:
            text: Lowercase input text
            
        Returns:
            Semantic boost vector
        """
        boost = [0.0] * min(100, self.embedding_dimension)  # Use first 100 dimensions
        
        # Color keywords
        color_keywords = {
            'red': 0.5, 'blue': 0.4, 'green': 0.3, 'black': 0.6, 'white': 0.5,
            'navy': 0.4, 'pink': 0.3, 'yellow': 0.3, 'purple': 0.3, 'gray': 0.4,
            'brown': 0.3, 'beige': 0.2, 'burgundy': 0.3, 'olive': 0.2
        }
        
        # Style keywords
        style_keywords = {
            'casual': 0.4, 'formal': 0.5, 'business': 0.5, 'evening': 0.4,
            'summer': 0.3, 'winter': 0.3, 'cocktail': 0.4, 'maxi': 0.3,
            'polo': 0.3, 'hoodie': 0.3, 'sweater': 0.4, 'jeans': 0.4,
            'dress': 0.5, 'shirt': 0.4, 'blouse': 0.3, 'skirt': 0.3
        }
        
        # Material keywords
        material_keywords = {
            'cotton': 0.3, 'silk': 0.4, 'wool': 0.3, 'polyester': 0.2,
            'linen': 0.3, 'denim': 0.4, 'leather': 0.5, 'suede': 0.3
        }
        
        # Apply boosts based on keywords found
        idx = 0
        for keyword, weight in color_keywords.items():
            if keyword in text and idx < len(boost):
                boost[idx] += weight
                idx += 1
        
        for keyword, weight in style_keywords.items():
            if keyword in text and idx < len(boost):
                boost[idx] += weight
                idx += 1
        
        for keyword, weight in material_keywords.items():
            if keyword in text and idx < len(boost):
                boost[idx] += weight
                idx += 1
        
        return boost
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the mock embedding service.
        
        Returns:
            Health status information
        """
        return {
            "status": "healthy",
            "service": "mock_embedding",
            "embedding_dimension": self.embedding_dimension,
            "model": self.model
        }


# Global mock service instance
mock_embedding_service = MockEmbeddingService()