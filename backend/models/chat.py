"""
Chat-related data models for messages and responses.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from .product import Product


class ChatMessage(BaseModel):
    """Incoming chat message from the user."""
    query: str = Field(..., description="User's text query")
    conversation_id: Optional[str] = Field(None, description="Optional conversation ID for context")
    audio_data: Optional[bytes] = Field(None, description="Optional audio data for voice input")
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "I'm looking for a red dress for a wedding",
                "conversation_id": "conv_456",
                "audio_data": None
            }
        }


class ChatResponse(BaseModel):
    """Response from the chatbot to the user."""
    message: str = Field(..., description="The chatbot's response message")
    products: List[Product] = Field(default_factory=list, description="List of recommended products")
    conversation_id: str = Field(..., description="Conversation ID for this exchange")
    step_type: Literal["thinking", "clarifying", "searching", "responding"] = Field(
        ..., description="Type of processing step being performed"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "I found some beautiful red dresses perfect for weddings. Here are my top recommendations:",
                "products": [
                    {
                        "id": "prod_123",
                        "name": "Elegant Red Evening Dress",
                        "description": "A stunning red dress perfect for special occasions",
                        "image_url": "https://example.com/dress.jpg",
                        "size": ["S", "M", "L"],
                        "color": ["Red"],
                        "style": "Evening",
                        "relevance_score": 0.95
                    }
                ],
                "conversation_id": "conv_456",
                "step_type": "responding"
            }
        }


class ClarificationQuestion(BaseModel):
    """Model for clarifying questions when user query is ambiguous."""
    question: str = Field(..., description="The clarifying question to ask the user")
    options: Optional[List[str]] = Field(None, description="Optional list of suggested responses")
    conversation_id: str = Field(..., description="Conversation ID for this clarification")
    
    class Config:
        json_schema_extra = {
            "example": {
                "question": "What type of occasion are you shopping for?",
                "options": ["Wedding", "Business meeting", "Casual outing", "Party"],
                "conversation_id": "conv_456"
            }
        }