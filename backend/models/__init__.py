"""
Data models for the e-commerce chatbot application.
"""
from .auth import AuthContext
from .chat import ChatMessage, ChatResponse
from .product import Product, ProductMatch

__all__ = [
    "AuthContext",
    "ChatMessage", 
    "ChatResponse",
    "Product",
    "ProductMatch"
]