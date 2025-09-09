"""
Unit tests for AzureOpenAIService with mocked external service responses.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from services.azure_openai_service import (
    AzureOpenAIService,
    AzureOpenAIError,
    AzureOpenAIRateLimitError,
    AzureOpenAIServiceUnavailableError,
    RetryConfig,
    EmbeddingResponse
)


class TestAzureOpenAIService:
    """Test suite for AzureOpenAIService."""
    
    @pytest.fixture
    def service(self):
        """Create AzureOpenAIService instance for testing."""
        return AzureOpenAIService(
            api_key="test-api-key",
            endpoint="https://test-openai.openai.azure.com",
            model="text-embedding-3-small",
            timeout=5.0,
            retry_config=RetryConfig(max_retries=2, base_delay=0.1, max_delay=1.0)
        )
    
    def test_init(self):
        """Test AzureOpenAIService initialization."""
        service = AzureOpenAIService(
            api_key="test-key",
            endpoint="https://test.openai.azure.com/",
            model="text-embedding-3-small",
            api_version="2024-02-01",
            timeout=10.0
        )
        
        assert service.api_key == "test-key"
        assert service.endpoint == "https://test.openai.azure.com"  # Should strip trailing slash
        assert service.model == "text-embedding-3-small"
        assert service.api_version == "2024-02-01"
        assert service.timeout == 10.0
        
        # Check URL construction
        expected_url = (
            "https://test.openai.azure.com/openai/deployments/text-embedding-3-small/embeddings"
            "?api-version=2024-02-01"
        )
        assert service.embeddings_url == expected_url
    
    def test_calculate_delay(self, service):
        """Test exponential backoff delay calculation."""
        # Test basic exponential backoff
        delay1 = service._calculate_delay(0)
        delay2 = service._calculate_delay(1)
        delay3 = service._calculate_delay(2)
        
        assert delay1 >= 0.05  # With jitter, should be at least half of base_delay
        assert delay2 > delay1  # Should increase
        assert delay3 > delay2  # Should continue increasing
        assert delay3 <= service.retry_config.max_delay  # Should not exceed max
    
    def test_should_retry(self, service):
        """Test retry logic decision making."""
        # Mock response objects
        success_response = MagicMock()
        success_response.status_code = 200
        
        rate_limit_response = MagicMock()
        rate_limit_response.status_code = 429
        
        server_error_response = MagicMock()
        server_error_response.status_code = 500
        
        client_error_response = MagicMock()
        client_error_response.status_code = 400
        
        # Test retry decisions
        assert not service._should_retry(success_response, 0)  # Success, no retry
        assert service._should_retry(rate_limit_response, 0)  # Rate limit, retry
        assert service._should_retry(server_error_response, 0)  # Server error, retry
        assert not service._should_retry(client_error_response, 0)  # Client error, no retry
        assert not service._should_retry(rate_limit_response, 3)  # Max retries exceeded
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_success(self, service):
        """Test successful embedding generation."""
        texts = ["Hello world", "How are you?"]
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"embedding": [0.1, 0.2, 0.3]},
                {"embedding": [0.4, 0.5, 0.6]}
            ],
            "usage": {"prompt_tokens": 10, "total_tokens": 10}
        }
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            result = await service.generate_embeddings(texts)
            
            assert len(result) == 2
            assert result[0] == [0.1, 0.2, 0.3]
            assert result[1] == [0.4, 0.5, 0.6]
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_empty_input(self, service):
        """Test embedding generation with empty input."""
        result = await service.generate_embeddings([])
        assert result == []
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_batching(self, service):
        """Test embedding generation with batching."""
        # Create 150 texts to test batching (batch_size=100)
        texts = [f"Text {i}" for i in range(150)]
        
        # Mock successful responses for both batches
        mock_response_1 = MagicMock()
        mock_response_1.status_code = 200
        mock_response_1.json.return_value = {
            "data": [{"embedding": [0.1, 0.2]} for _ in range(100)],
            "usage": {"prompt_tokens": 100, "total_tokens": 100}
        }
        
        mock_response_2 = MagicMock()
        mock_response_2.status_code = 200
        mock_response_2.json.return_value = {
            "data": [{"embedding": [0.3, 0.4]} for _ in range(50)],
            "usage": {"prompt_tokens": 50, "total_tokens": 50}
        }
        
        with patch.object(service, '_make_request_with_retry', side_effect=[mock_response_1, mock_response_2]):
            with patch('asyncio.sleep'):  # Mock the delay between batches
                result = await service.generate_embeddings(texts, batch_size=100)
                
                assert len(result) == 150
                # First 100 should have [0.1, 0.2]
                assert all(emb == [0.1, 0.2] for emb in result[:100])
                # Last 50 should have [0.3, 0.4]
                assert all(emb == [0.3, 0.4] for emb in result[100:])
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_no_data(self, service):
        """Test embedding generation with API response missing data."""
        texts = ["Hello world"]
        
        # Mock response without data field
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"usage": {"prompt_tokens": 5}}
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(AzureOpenAIError, match="returned no data"):
                await service.generate_embeddings(texts)
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_malformed_data(self, service):
        """Test embedding generation with malformed API response."""
        texts = ["Hello world"]
        
        # Mock response with malformed data
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [{"no_embedding_field": "invalid"}]
        }
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(AzureOpenAIError, match="malformed data"):
                await service.generate_embeddings(texts)
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_rate_limit(self, service):
        """Test embedding generation with rate limiting."""
        texts = ["Hello world"]
        
        # Mock rate limit response
        mock_response = MagicMock()
        mock_response.status_code = 429
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(AzureOpenAIRateLimitError):
                await service.generate_embeddings(texts)
    
    @pytest.mark.asyncio
    async def test_generate_embeddings_api_error(self, service):
        """Test embedding generation with API error."""
        texts = ["Hello world"]
        
        # Mock API error response
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.json.return_value = {"error": {"message": "Invalid input"}}
        mock_response.text = "Bad Request"
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(AzureOpenAIError, match="Azure OpenAI embeddings API error: 400"):
                await service.generate_embeddings(texts)
    
    @pytest.mark.asyncio
    async def test_generate_single_embedding_success(self, service):
        """Test successful single embedding generation."""
        text = "Hello world"
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [{"embedding": [0.1, 0.2, 0.3]}]
        }
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            result = await service.generate_single_embedding(text)
            
            assert result == [0.1, 0.2, 0.3]
    
    @pytest.mark.asyncio
    async def test_generate_single_embedding_empty_result(self, service):
        """Test single embedding generation with empty result."""
        with patch.object(service, 'generate_embeddings', return_value=[]):
            result = await service.generate_single_embedding("test")
            assert result == []
    
    def test_get_embedding_dimension(self):
        """Test embedding dimension retrieval for different models."""
        # Test known models
        service_ada = AzureOpenAIService("key", "endpoint", "text-embedding-3-small")
        assert service_ada.get_embedding_dimension() == 1536
        
        service_small = AzureOpenAIService("key", "endpoint", "text-embedding-3-small")
        assert service_small.get_embedding_dimension() == 1536
        
        service_large = AzureOpenAIService("key", "endpoint", "text-embedding-3-large")
        assert service_large.get_embedding_dimension() == 3072
        
        # Test unknown model (should default to 1536 dimensions)
        service_unknown = AzureOpenAIService("key", "endpoint", "unknown-model")
        assert service_unknown.get_embedding_dimension() == 1536
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_success(self, service):
        """Test successful request without retries."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        with patch.object(service.client, 'request', return_value=mock_response):
            result = await service._make_request_with_retry("POST", service.embeddings_url)
            assert result.status_code == 200
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_rate_limit_with_retry_after(self, service):
        """Test request with rate limiting and Retry-After header."""
        # Mock rate limit response with Retry-After header
        mock_response_429 = MagicMock()
        mock_response_429.status_code = 429
        mock_response_429.headers = {"Retry-After": "0.1"}
        
        # Mock successful response after retry
        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        
        with patch.object(service.client, 'request', side_effect=[mock_response_429, mock_response_200]):
            with patch('asyncio.sleep') as mock_sleep:
                result = await service._make_request_with_retry("POST", service.embeddings_url)
                
                assert result.status_code == 200
                mock_sleep.assert_called_once_with(0.1)  # Should use Retry-After value
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_network_error(self, service):
        """Test request with network error and retry."""
        # Mock network error followed by success
        network_error = httpx.ConnectError("Connection failed")
        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        
        with patch.object(service.client, 'request', side_effect=[network_error, mock_response_200]):
            with patch('asyncio.sleep'):
                result = await service._make_request_with_retry("POST", service.embeddings_url)
                assert result.status_code == 200
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_max_retries_exceeded(self, service):
        """Test request that exceeds maximum retries."""
        # Mock persistent server error
        mock_response_500 = MagicMock()
        mock_response_500.status_code = 500
        
        with patch.object(service.client, 'request', return_value=mock_response_500):
            with patch('asyncio.sleep'):
                with pytest.raises(AzureOpenAIServiceUnavailableError):
                    await service._make_request_with_retry("POST", service.embeddings_url)
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, service):
        """Test successful health check."""
        # Mock successful embedding generation
        with patch.object(service, 'generate_single_embedding', return_value=[0.1, 0.2, 0.3]):
            result = await service.health_check()
            
            assert result["status"] == "healthy"
            assert result["model"] == "text-embedding-3-small"
            assert result["embedding_dimension"] == 3
            assert "latency_ms" in result
            assert "timestamp" in result
    
    @pytest.mark.asyncio
    async def test_health_check_failure(self, service):
        """Test health check with service failure."""
        with patch.object(service, 'generate_single_embedding', side_effect=Exception("Service down")):
            result = await service.health_check()
            
            assert result["status"] == "unhealthy"
            assert result["model"] == "text-embedding-3-small"
            assert "Service down" in result["error"]
            assert "timestamp" in result
    
    @pytest.mark.asyncio
    async def test_validate_configuration_valid(self, service):
        """Test configuration validation with valid config."""
        with patch.object(service, 'health_check', return_value={"status": "healthy"}):
            result = await service.validate_configuration()
            
            assert result["valid"] is True
            assert result["issues"] == []
            assert result["connectivity"] == "healthy"
            assert result["endpoint"] == service.endpoint
            assert result["model"] == service.model
    
    @pytest.mark.asyncio
    async def test_validate_configuration_missing_fields(self):
        """Test configuration validation with missing fields."""
        service = AzureOpenAIService(api_key="", endpoint="", model="")
        
        result = await service.validate_configuration()
        
        assert result["valid"] is False
        assert "API key is missing" in result["issues"]
        assert "Endpoint is missing" in result["issues"]
        assert "Model is missing" in result["issues"]
        assert result["connectivity"] is None
    
    @pytest.mark.asyncio
    async def test_validate_configuration_connectivity_failure(self, service):
        """Test configuration validation with connectivity failure."""
        with patch.object(service, 'health_check', side_effect=Exception("Connection failed")):
            result = await service.validate_configuration()
            
            assert result["valid"] is True  # Config fields are valid
            assert result["issues"] == []
            assert "failed: Connection failed" in result["connectivity"]
    
    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test service as async context manager."""
        service = AzureOpenAIService(
            api_key="test",
            endpoint="https://test.openai.azure.com",
            model="text-embedding-3-small"
        )
        
        async with service as svc:
            assert svc is service
            # Client should be available
            assert svc.client is not None
        
        # Client should be closed after context exit
        # Note: In real usage, the client would be closed, but in tests we can't easily verify this
    
    @pytest.mark.asyncio
    async def test_close(self, service):
        """Test explicit service closure."""
        with patch.object(service.client, 'aclose') as mock_close:
            await service.close()
            mock_close.assert_called_once()


class TestEmbeddingResponse:
    """Test suite for EmbeddingResponse model."""
    
    def test_embedding_response_creation(self):
        """Test EmbeddingResponse model creation."""
        response = EmbeddingResponse(
            embeddings=[[0.1, 0.2], [0.3, 0.4]],
            model="text-embedding-3-small",
            usage={"prompt_tokens": 10, "total_tokens": 10}
        )
        
        assert len(response.embeddings) == 2
        assert response.embeddings[0] == [0.1, 0.2]
        assert response.embeddings[1] == [0.3, 0.4]
        assert response.model == "text-embedding-3-small"
        assert response.usage["prompt_tokens"] == 10