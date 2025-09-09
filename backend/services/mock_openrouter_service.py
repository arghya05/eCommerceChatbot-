"""
Mock OpenRouter service for demo purposes when OpenRouter API is not available.
"""

import json
import logging
from typing import Dict, Any, List, Optional, AsyncGenerator
from datetime import datetime

logger = logging.getLogger(__name__)


class MockOpenRouterService:
    """
    Mock OpenRouter service that provides canned responses for demo purposes.
    
    This service allows the application to work without external LLM API dependencies.
    """
    
    def __init__(self):
        """Initialize mock OpenRouter service."""
        self.model = "mock-llm-model"
        logger.info("MockOpenRouterService initialized")
    
    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: int = 1000,
        temperature: float = 0.7,
        stream: bool = False
    ) -> AsyncGenerator[str, None]:
        """
        Generate a mock response based on the input messages.
        
        Args:
            messages: List of message dictionaries
            model: Model name (ignored in mock)
            max_tokens: Maximum tokens (ignored in mock)
            temperature: Temperature (ignored in mock)
            stream: Whether to stream (ignored in mock)
            
        Yields:
            Response chunks
        """
        logger.info(f"Generating mock response for {len(messages)} messages")
        
        # Check if this is a query understanding task (JSON response expected)
        system_message = ""
        user_message = ""
        
        for msg in messages:
            if msg.get("role") == "system":
                system_message = msg.get("content", "").lower()
            elif msg.get("role") == "user":
                user_message = msg.get("content", "").lower()
        
        # Generate the response
        if "json" in system_message and ("intent" in system_message or "ambiguous" in system_message):
            response = self._generate_query_understanding_response(user_message)
        else:
            response = self._generate_conversational_response(user_message)
        
        # Yield the response as chunks (simulate streaming)
        if stream:
            words = response.split()
            for i, word in enumerate(words):
                if i == 0:
                    yield word
                else:
                    yield f" {word}"
                
                # Small delay to simulate real streaming
                import asyncio
                await asyncio.sleep(0.05)
        else:
            # For non-streaming, yield the complete response
            yield response
    
    def _generate_query_understanding_response(self, user_message: str) -> str:
        """Generate a JSON response for query understanding."""
        # Simple logic to determine if query is ambiguous
        is_ambiguous = False
        intent = user_message.strip()
        
        # Check for ambiguous patterns
        if any(word in user_message for word in ["something", "anything", "stuff", "things"]):
            is_ambiguous = True
        elif len(user_message.split()) < 3:
            is_ambiguous = True
        
        return json.dumps({
            "intent": intent,
            "is_ambiguous": is_ambiguous
        })
    
    def _generate_conversational_response(self, user_message: str) -> str:
        """Generate a conversational response."""
        # Generate contextual responses based on keywords
        if any(keyword in user_message for keyword in ["hello", "hi", "hey", "greetings"]):
            return "Hello! I'm here to help you find the perfect products. What are you looking for today?"
        
        elif any(keyword in user_message for keyword in ["dress", "dresses"]):
            return "I'd be happy to help you find a dress! What type of dress are you looking for? Are you shopping for a special occasion like a wedding, party, or business event? And do you have any color preferences?"
        
        elif any(keyword in user_message for keyword in ["shirt", "shirts", "top", "tops"]):
            return "Great choice! I can help you find the perfect shirt or top. Are you looking for something casual, formal, or business appropriate? Any particular style or color in mind?"
        
        elif any(keyword in user_message for keyword in ["shoes", "sneakers", "boots", "heels"]):
            return "Perfect! I can help you find great shoes. What type of shoes are you looking for? Sneakers for casual wear, boots for durability, heels for special occasions, or something else?"
        
        elif any(keyword in user_message for keyword in ["jeans", "pants", "trousers"]):
            return "Excellent! I can help you find the right bottoms. Are you looking for casual jeans, formal trousers, or something in between? What's your preferred fit and color?"
        
        elif any(keyword in user_message for keyword in ["red", "blue", "green", "black", "white"]):
            color = next((color for color in ["red", "blue", "green", "black", "white"] if color in user_message), "")
            return f"Great choice with {color}! {color.capitalize()} is a versatile color. What type of item are you looking for in {color}?"
        
        elif any(keyword in user_message for keyword in ["casual", "formal", "business", "evening"]):
            style = next((style for style in ["casual", "formal", "business", "evening"] if style in user_message), "")
            return f"Perfect! {style.capitalize()} wear is a great choice. What specific type of {style} item are you looking for?"
        
        elif any(keyword in user_message for keyword in ["wedding", "party", "work", "date"]):
            occasion = next((occasion for occasion in ["wedding", "party", "work", "date"] if occasion in user_message), "")
            return f"How exciting! Shopping for a {occasion} is always fun. What type of outfit are you envisioning? I can help you find the perfect pieces."
        
        elif any(keyword in user_message for keyword in ["size", "small", "medium", "large", "xl"]):
            return "I can help you find items in your size! What type of clothing are you looking for, and I'll show you available options in your preferred size."
        
        elif any(keyword in user_message for keyword in ["price", "budget", "cheap", "expensive", "cost"]):
            return "I understand budget is important! What type of item are you looking for? I can help you find options across different price ranges."
        
        elif any(keyword in user_message for keyword in ["thank", "thanks", "bye", "goodbye"]):
            return "You're welcome! I hope you found what you were looking for. Feel free to come back anytime if you need help finding more great products!"
        
        else:
            # Generic helpful response
            return "I'd be happy to help you find what you're looking for! Could you tell me more about what type of product you need? For example, are you looking for clothing, shoes, or accessories? Any specific style, color, or occasion in mind?"
    
    async def generate_streaming_response(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: int = 1000,
        temperature: float = 0.7
    ) -> AsyncGenerator[str, None]:
        """
        Generate a streaming mock response.
        
        Args:
            messages: List of message dictionaries
            model: Model name (ignored in mock)
            max_tokens: Maximum tokens (ignored in mock)
            temperature: Temperature (ignored in mock)
            
        Yields:
            Response chunks
        """
        response = await self.generate_response(messages, model, max_tokens, temperature, stream=True)
        
        # Simulate streaming by yielding words one by one
        words = response.split()
        for i, word in enumerate(words):
            if i == 0:
                yield word
            else:
                yield f" {word}"
            
            # Small delay to simulate real streaming
            import asyncio
            await asyncio.sleep(0.05)
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the mock OpenRouter service.
        
        Returns:
            Health status information
        """
        return {
            "status": "healthy",
            "service": "mock_openrouter",
            "model": self.model,
            "timestamp": datetime.utcnow().isoformat()
        }


# Global mock service instance
mock_openrouter_service = MockOpenRouterService()