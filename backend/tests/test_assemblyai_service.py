"""
Unit tests for AssemblyAI service.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
import assemblyai as aai

from backend.services.assemblyai_service import (
    AssemblyAIService, 
    AssemblyAIError, 
    AssemblyAIRateLimitError, 
    AssemblyAIServiceUnavailableError,
    RetryConfig
)


class TestAssemblyAIService:
    """Test cases for AssemblyAI service."""
    
    @pytest.fixture
    def service(self):
        """Create AssemblyAI service instance for testing."""
        return AssemblyAIService(
            api_key="test-key"
        )
    
    def test_service_initialization(self, service):
        """Test service initialization."""
        assert service.api_key == "test-key"
        assert service.retry_config.max_retries == 3
        assert service.transcriber is not None
    
    def test_calculate_delay(self, service):
        """Test exponential backoff delay calculation."""
        # Test basic exponential backoff
        delay1 = service._calculate_delay(0)
        delay2 = service._calculate_delay(1)
        delay3 = service._calculate_delay(2)
        
        # Should increase exponentially
        assert delay1 < delay2 < delay3
        
        # Should not exceed max delay
        max_delay_attempt = service._calculate_delay(10)
        assert max_delay_attempt <= service.retry_config.max_delay
    
    def test_should_retry_logic(self, service):
        """Test retry logic for different exception types."""
        # Should retry on network errors
        assert service._should_retry(ConnectionError("Network error"), 0)
        assert service._should_retry(TimeoutError("Timeout"), 1)
        
        # Should retry on rate limit errors
        rate_limit_error = Exception("Rate limit exceeded")
        assert service._should_retry(rate_limit_error, 0)
        
        # Should not retry after max attempts
        assert not service._should_retry(ConnectionError("Network error"), 3)
        
        # Should not retry on unknown errors by default
        unknown_error = ValueError("Unknown error")
        assert not service._should_retry(unknown_error, 0)
    
    @pytest.mark.asyncio
    async def test_speech_to_text_success(self, service):
        """Test successful speech-to-text conversion."""
        # Mock successful transcript
        mock_transcript = MagicMock()
        mock_transcript.text = "Hello world"
        mock_transcript.error = None
        
        with patch.object(service.transcriber, 'transcribe', return_value=mock_transcript):
            with patch('tempfile.NamedTemporaryFile') as mock_temp_file:
                mock_temp_file.return_value.__enter__.return_value.name = "/tmp/test.webm"
                
                result = await service.speech_to_text(b"fake_audio_data", "webm")
                
                assert result == "Hello world"
    
    @pytest.mark.asyncio
    async def test_speech_to_text_empty_result(self, service):
        """Test STT with empty transcript."""
        # Mock transcript with empty text
        mock_transcript = MagicMock()
        mock_transcript.text = ""
        mock_transcript.error = None
        
        with patch.object(service.transcriber, 'transcribe', return_value=mock_transcript):
            with patch('tempfile.NamedTemporaryFile') as mock_temp_file:
                mock_temp_file.return_value.__enter__.return_value.name = "/tmp/test.webm"
                
                with pytest.raises(Exception, match="empty result"):
                    await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_speech_to_text_api_error(self, service):
        """Test STT with API error."""
        # Mock transcript with error
        mock_transcript = MagicMock()
        mock_transcript.text = None
        mock_transcript.error = "API Error: Invalid audio format"
        
        with patch.object(service.transcriber, 'transcribe', return_value=mock_transcript):
            with patch('tempfile.NamedTemporaryFile') as mock_temp_file:
                mock_temp_file.return_value.__enter__.return_value.name = "/tmp/test.webm"
                
                with pytest.raises(AssemblyAIError):
                    await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_speech_to_text_rate_limit_error(self, service):
        """Test STT with rate limiting."""
        # Mock transcript with rate limit error
        mock_transcript = MagicMock()
        mock_transcript.text = None
        mock_transcript.error = "Rate limit exceeded"
        
        with patch.object(service.transcriber, 'transcribe', return_value=mock_transcript):
            with patch('tempfile.NamedTemporaryFile') as mock_temp_file:
                mock_temp_file.return_value.__enter__.return_value.name = "/tmp/test.webm"
                
                with pytest.raises(Exception):  # Should be caught and converted to RateLimitError
                    await service.speech_to_text(b"fake_audio_data")
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, service):
        """Test successful health check."""
        result = await service.health_check()
        
        assert result["status"] == "healthy"
        assert result["service"] == "assemblyai"
        assert "latency_ms" in result
        assert "timestamp" in result
    
    @pytest.mark.asyncio
    async def test_health_check_invalid_key(self):
        """Test health check with invalid API key."""
        service = AssemblyAIService(api_key="")
        
        result = await service.health_check()
        
        assert result["status"] == "unhealthy"
        assert "Invalid or missing API key" in result["error"]
    
    def test_retry_config_customization(self):
        """Test custom retry configuration."""
        custom_config = RetryConfig(
            max_retries=5,
            base_delay=2.0,
            max_delay=120.0
        )
        
        service = AssemblyAIService(
            api_key="test-key",
            retry_config=custom_config
        )
        
        assert service.retry_config.max_retries == 5
        assert service.retry_config.base_delay == 2.0
        assert service.retry_config.max_delay == 120.0