"""
Unit tests for Pydantic data models.
"""
import pytest
from datetime import datetime, timedelta
from pydantic import ValidationError

from backend.models.auth import AuthContext, User, Session, Conversation
from backend.models.chat import ChatMessage, ChatResponse, ClarificationQuestion
from backend.models.product import Product, ProductMatch, ProductCatalog


class TestAuthModels:
    """Test authentication-related models."""
    
    def test_auth_context_valid(self):
        """Test AuthContext with valid data."""
        auth = AuthContext(
            user_id="user_123",
            tenant_id="tenant_abc", 
            session_id="session_xyz"
        )
        assert auth.user_id == "user_123"
        assert auth.tenant_id == "tenant_abc"
        assert auth.session_id == "session_xyz"
    
    def test_auth_context_missing_fields(self):
        """Test AuthContext validation with missing required fields."""
        with pytest.raises(ValidationError):
            AuthContext(user_id="user_123")  # Missing tenant_id and session_id
    
    def test_user_model_valid(self):
        """Test User model with valid data."""
        user = User(
            id="user_123",
            email="test@example.com",
            tenant_id="tenant_abc"
        )
        assert user.id == "user_123"
        assert user.email == "test@example.com"
        assert user.tenant_id == "tenant_abc"
        assert isinstance(user.created_at, datetime)
    
    def test_user_model_invalid_email(self):
        """Test User model with invalid email format."""
        # Note: Basic validation - more complex email validation would require custom validator
        user = User(
            id="user_123",
            email="invalid-email",
            tenant_id="tenant_abc"
        )
        # Pydantic doesn't validate email format by default, just that it's a string
        assert user.email == "invalid-email"
    
    def test_session_model_valid(self):
        """Test Session model with valid data."""
        expires_at = datetime.utcnow() + timedelta(hours=24)
        session = Session(
            id="session_xyz",
            user_id="user_123",
            tenant_id="tenant_abc",
            ip="192.168.1.1",
            user_agent="Mozilla/5.0",
            expires_at=expires_at
        )
        assert session.id == "session_xyz"
        assert session.user_id == "user_123"
        assert session.tenant_id == "tenant_abc"
        assert session.ip == "192.168.1.1"
        assert session.expires_at == expires_at
    
    def test_conversation_model_valid(self):
        """Test Conversation model with valid data."""
        conversation = Conversation(
            id="conv_456",
            user_id="user_123",
            tenant_id="tenant_abc",
            thread_id="thread_789",
            title="Test conversation"
        )
        assert conversation.id == "conv_456"
        assert conversation.user_id == "user_123"
        assert conversation.tenant_id == "tenant_abc"
        assert conversation.thread_id == "thread_789"
        assert conversation.title == "Test conversation"


class TestChatModels:
    """Test chat-related models."""
    
    def test_chat_message_text_only(self):
        """Test ChatMessage with text query only."""
        message = ChatMessage(
            query="I'm looking for a red dress",
            conversation_id="conv_456"
        )
        assert message.query == "I'm looking for a red dress"
        assert message.conversation_id == "conv_456"
        assert message.audio_data is None
    
    def test_chat_message_with_audio(self):
        """Test ChatMessage with audio data."""
        audio_data = b"fake_audio_data"
        message = ChatMessage(
            query="",
            audio_data=audio_data
        )
        assert message.query == ""
        assert message.audio_data == audio_data
    
    def test_chat_response_valid(self):
        """Test ChatResponse with valid data."""
        product = Product(
            id="prod_123",
            name="Red Dress",
            description="Beautiful red dress",
            image_url="https://example.com/dress.jpg",
            size=["S", "M", "L"],
            color=["Red"],
            style="Casual"
        )
        
        response = ChatResponse(
            message="Here are some red dresses I found:",
            products=[product],
            conversation_id="conv_456",
            step_type="responding"
        )
        
        assert response.message == "Here are some red dresses I found:"
        assert len(response.products) == 1
        assert response.products[0].name == "Red Dress"
        assert response.conversation_id == "conv_456"
        assert response.step_type == "responding"
    
    def test_chat_response_invalid_step_type(self):
        """Test ChatResponse with invalid step_type."""
        with pytest.raises(ValidationError):
            ChatResponse(
                message="Test message",
                conversation_id="conv_456",
                step_type="invalid_step"  # Not in allowed literals
            )
    
    def test_clarification_question_valid(self):
        """Test ClarificationQuestion with valid data."""
        question = ClarificationQuestion(
            question="What occasion is this for?",
            options=["Wedding", "Party", "Work"],
            conversation_id="conv_456"
        )
        
        assert question.question == "What occasion is this for?"
        assert question.options == ["Wedding", "Party", "Work"]
        assert question.conversation_id == "conv_456"


class TestProductModels:
    """Test product-related models."""
    
    def test_product_model_valid(self):
        """Test Product model with valid data."""
        product = Product(
            id="prod_123",
            name="Red Evening Dress",
            description="Elegant red dress for special occasions",
            image_url="https://example.com/dress.jpg",
            size=["XS", "S", "M", "L", "XL"],
            color=["Red", "Burgundy"],
            style="Evening",
            price=299.99,
            relevance_score=0.95
        )
        
        assert product.id == "prod_123"
        assert product.name == "Red Evening Dress"
        assert product.description == "Elegant red dress for special occasions"
        assert product.image_url == "https://example.com/dress.jpg"
        assert product.size == ["XS", "S", "M", "L", "XL"]
        assert product.color == ["Red", "Burgundy"]
        assert product.style == "Evening"
        assert product.price == 299.99
        assert product.relevance_score == 0.95
    
    def test_product_model_minimal(self):
        """Test Product model with minimal required fields."""
        product = Product(
            id="prod_123",
            name="Test Product",
            description="Test description",
            image_url="https://example.com/image.jpg",
            size=["One Size"],
            color=["Black"],
            style="Casual"
        )
        
        assert product.price is None
        assert product.relevance_score is None
    
    def test_product_match_valid(self):
        """Test ProductMatch model with valid data."""
        product = Product(
            id="prod_123",
            name="Red Dress",
            description="Beautiful red dress",
            image_url="https://example.com/dress.jpg",
            size=["S", "M", "L"],
            color=["Red"],
            style="Casual"
        )
        
        match = ProductMatch(
            product=product,
            score=0.87,
            reasoning="Matches color and style preferences"
        )
        
        assert match.product.name == "Red Dress"
        assert match.score == 0.87
        assert match.reasoning == "Matches color and style preferences"
    
    def test_product_catalog_valid(self):
        """Test ProductCatalog model with valid data."""
        products = [
            Product(
                id="prod_1",
                name="Product 1",
                description="Description 1",
                image_url="https://example.com/1.jpg",
                size=["S"],
                color=["Red"],
                style="Casual"
            ),
            Product(
                id="prod_2",
                name="Product 2", 
                description="Description 2",
                image_url="https://example.com/2.jpg",
                size=["M"],
                color=["Blue"],
                style="Formal"
            )
        ]
        
        catalog = ProductCatalog(
            products=products,
            tenant_id="tenant_abc",
            last_updated="2024-01-01T00:00:00Z"
        )
        
        assert len(catalog.products) == 2
        assert catalog.tenant_id == "tenant_abc"
        assert catalog.last_updated == "2024-01-01T00:00:00Z"
    
    def test_product_model_validation_errors(self):
        """Test Product model validation with missing required fields."""
        with pytest.raises(ValidationError):
            Product(
                id="prod_123",
                name="Test Product"
                # Missing required fields
            )