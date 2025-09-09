"""
Unit tests for OpenRouterService with mocked external service responses.
"""

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from services.openrouter_service import (
    OpenRouterService,
    OpenRouterError,
    OpenRouterRateLimitError,
    OpenRouterServiceUnavailableError,
    RetryConfig
)


class TestOpenRouterService:
    """Test suite for OpenRouterService."""
    
    @pytest.fixture
    def service(self):
        """Create OpenRouterService instance for testing."""
        return OpenRouterService(
            api_key="test-api-key",
            base_url="https://test-openrouter.ai/api/v1",
            timeout=5.0,
            retry_config=RetryConfig(max_retries=2, base_delay=0.1, max_delay=1.0)
        )
    
    @pytest.fixture
    def mock_client(self):
        """Create mock HTTP client."""
        return AsyncMock(spec=httpx.AsyncClient)
    
    def test_init(self):
        """Test OpenRouterService initialization."""
        service = OpenRouterService(
            api_key="test-key",
            base_url="https://test.com/api/v1",
            timeout=10.0
        )
        
        assert service.api_key == "test-key"
        assert service.base_url == "https://test.com/api/v1"
        assert service.timeout == 10.0
        assert service.stt_model == "google/gemini-2.5-flash-lite-preview-06-17"  # Deprecated
        assert service.llm_model == "google/gemini-2.5-flash-lite"
    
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
    async def test_speech_to_text_success(self, service):
        """Test successful speech-to-text conversion."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"text": "Hello world"}
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            result = await service.speech_to_text(b"fake_audio_data", "webm")
            
            assert result == "Hello world"
    
    @pytest.mark.asyncio
    async def test_speech_to_text_empty_result(self, service):
        """Test STT with empty transcript."""
        # Mock response with empty text
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"text": ""}
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(OpenRouterError, match="empty result"):
                await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_speech_to_text_rate_limit(self, service):
        """Test STT with rate limiting."""
        # Mock rate limit response
        mock_response = MagicMock()
        mock_response.status_code = 429
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(OpenRouterRateLimitError):
                await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_speech_to_text_api_error(self, service):
        """Test STT with API error."""
        # Mock API error response
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.json.return_value = {"error": "Invalid audio format"}
        mock_response.text = "Bad Request"
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(OpenRouterError, match="STT API error: 400"):
                await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_generate_response_streaming_success(self, service):
        """Test successful streaming LLM response generation."""
        messages = [{"role": "user", "content": "Hello"}]
        
        # Create async iterator for lines
        class MockAsyncIterator:
            def __init__(self, lines):
                self.lines = lines
                self.index = 0
            
            def __aiter__(self):
                return self
            
            async def __anext__(self):
                if self.index >= len(self.lines):
                    raise StopAsyncIteration
                line = self.lines[self.index]
                self.index += 1
                return line
        
        lines = [
            "data: {\"choices\": [{\"delta\": {\"content\": \"Hello\"}}]}",
            "data: {\"choices\": [{\"delta\": {\"content\": \" there\"}}]}",
            "data: [DONE]"
        ]
        
        # Mock streaming response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.aiter_lines = MagicMock(return_value=MockAsyncIterator(lines))
        
        # Mock the context manager
        mock_stream = AsyncMock()
        mock_stream.__aenter__.return_value = mock_response
        mock_stream.__aexit__.return_value = None
        
        with patch.object(service.client, 'stream', return_value=mock_stream):
            chunks = []
            async for chunk in service.generate_response(messages, stream=True):
                chunks.append(chunk)
            
            assert chunks == ["Hello", " there"]
    
    @pytest.mark.asyncio
    async def test_generate_response_non_streaming_success(self, service):
        """Test successful non-streaming LLM response generation."""
        messages = [{"role": "user", "content": "Hello"}]
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "Hello there!"}}]
        }
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            chunks = []
            async for chunk in service.generate_response(messages, stream=False):
                chunks.append(chunk)
            
            assert chunks == ["Hello there!"]
    
    @pytest.mark.asyncio
    async def test_generate_response_rate_limit(self, service):
        """Test LLM generation with rate limiting."""
        messages = [{"role": "user", "content": "Hello"}]
        
        # Mock rate limit response for streaming
        mock_response = AsyncMock()
        mock_response.status_code = 429
        
        mock_stream = AsyncMock()
        mock_stream.__aenter__.return_value = mock_response
        mock_stream.__aexit__.return_value = None
        
        with patch.object(service.client, 'stream', return_value=mock_stream):
            with pytest.raises(OpenRouterRateLimitError):
                async for _ in service.generate_response(messages, stream=True):
                    pass
    
    @pytest.mark.asyncio
    async def test_generate_response_api_error(self, service):
        """Test LLM generation with API error."""
        messages = [{"role": "user", "content": "Hello"}]
        
        # Mock API error response for non-streaming
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.json.return_value = {"error": "Invalid request"}
        mock_response.text = "Bad Request"
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(OpenRouterError, match="LLM API error: 400"):
                async for _ in service.generate_response(messages, stream=False):
                    pass
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_success(self, service):
        """Test successful request without retries."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        with patch.object(service.client, 'request', return_value=mock_response):
            result = await service._make_request_with_retry("GET", "https://test.com")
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
                result = await service._make_request_with_retry("GET", "https://test.com")
                
                assert result.status_code == 200
                mock_sleep.assert_called_once_with(0.1)  # Should use Retry-After value
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_server_error(self, service):
        """Test request with server error and retry."""
        # Mock server error response
        mock_response_500 = MagicMock()
        mock_response_500.status_code = 500
        
        # Mock successful response after retry
        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        
        with patch.object(service.client, 'request', side_effect=[mock_response_500, mock_response_200]):
            with patch('asyncio.sleep'):
                result = await service._make_request_with_retry("GET", "https://test.com")
                assert result.status_code == 200
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_network_error(self, service):
        """Test request with network error and retry."""
        # Mock network error followed by success
        network_error = httpx.ConnectError("Connection failed")
        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        
        with patch.object(service.client, 'request', side_effect=[network_error, mock_response_200]):
            with patch('asyncio.sleep'):
                result = await service._make_request_with_retry("GET", "https://test.com")
                assert result.status_code == 200
    
    @pytest.mark.asyncio
    async def test_make_request_with_retry_max_retries_exceeded(self, service):
        """Test request that exceeds maximum retries."""
        # Mock persistent server error
        mock_response_500 = MagicMock()
        mock_response_500.status_code = 500
        
        with patch.object(service.client, 'request', return_value=mock_response_500):
            with patch('asyncio.sleep'):
                with pytest.raises(OpenRouterServiceUnavailableError):
                    await service._make_request_with_retry("GET", "https://test.com")
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, service):
        """Test successful health check."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        with patch.object(service, '_make_request_with_retry', return_value=mock_response):
            result = await service.health_check()
            
            assert result["status"] == "healthy"
            assert result["status_code"] == 200
            assert "latency_ms" in result
            assert "timestamp" in result
    
    @pytest.mark.asyncio
    async def test_health_check_failure(self, service):
        """Test health check with service failure."""
        with patch.object(service, '_make_request_with_retry', side_effect=Exception("Service down")):
            result = await service.health_check()
            
            assert result["status"] == "unhealthy"
            assert "Service down" in result["error"]
            assert "timestamp" in result
    
    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test service as async context manager."""
        service = OpenRouterService(api_key="test", base_url="https://test.com")
        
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


class TestRetryConfig:
    """Test suite for RetryConfig."""
    
    def test_default_config(self):
        """Test default retry configuration."""
        config = RetryConfig()
        
        assert config.max_retries == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter is True
    
    def test_custom_config(self):
        """Test custom retry configuration."""
        config = RetryConfig(
            max_retries=5,
            base_delay=0.5,
            max_delay=30.0,
            exponential_base=1.5,
            jitter=False
        )
        
        assert config.max_retries == 5
        assert config.base_delay == 0.5
        assert config.max_delay == 30.0
        assert config.exponential_base == 1.5
        assert config.jitter is False