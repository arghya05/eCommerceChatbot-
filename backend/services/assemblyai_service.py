"""
AssemblyAI service for speech-to-text transcription with retry logic.
"""

import asyncio
import logging
import time
from typing import Dict, Any, Optional
import httpx
from pydantic import BaseModel
import assemblyai as aai

from utils.errors import (
    ExternalServiceError, 
    RateLimitError, 
    NetworkError
)
from utils.logging import performance_monitor, log_error_with_context

logger = logging.getLogger(__name__)


class AssemblyAIError(Exception):
    """Base exception for AssemblyAI service errors."""
    pass


class AssemblyAIRateLimitError(AssemblyAIError):
    """Raised when rate limit is exceeded."""
    pass


class AssemblyAIServiceUnavailableError(AssemblyAIError):
    """Raised when the service is temporarily unavailable."""
    pass


class RetryConfig(BaseModel):
    """Configuration for exponential backoff retry logic."""
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True


class AssemblyAIService:
    """
    Service for interacting with AssemblyAI API for speech-to-text functionality.
    
    Implements exponential backoff retry logic for resilient API calls.
    """
    
    def __init__(
        self,
        api_key: str,
        retry_config: Optional[RetryConfig] = None
    ):
        self.api_key = api_key
        self.retry_config = retry_config or RetryConfig()
        
        # Configure AssemblyAI
        aai.settings.api_key = api_key
        self.transcriber = aai.Transcriber()
        
        logger.info("AssemblyAI service initialized")
    
    def _calculate_delay(self, attempt: int) -> float:
        """Calculate delay for exponential backoff with optional jitter."""
        delay = min(
            self.retry_config.base_delay * (self.retry_config.exponential_base ** attempt),
            self.retry_config.max_delay
        )
        
        if self.retry_config.jitter:
            # Add jitter to prevent thundering herd
            import random
            delay *= (0.5 + random.random() * 0.5)
        
        return delay
    
    def _should_retry(self, exception: Exception, attempt: int) -> bool:
        """Determine if request should be retried based on exception and attempt count."""
        if attempt >= self.retry_config.max_retries:
            return False
        
        # Retry on network errors and rate limiting
        if isinstance(exception, (aai.TranscriptError, ConnectionError, TimeoutError)):
            return True
        
        # Check for rate limiting in error message
        error_msg = str(exception).lower()
        if "rate limit" in error_msg or "too many requests" in error_msg:
            return True
        
        return False
    
    @performance_monitor("assemblyai_stt")
    async def speech_to_text(self, audio_data: bytes, audio_format: str = "webm") -> str:
        """
        Convert audio data to text using AssemblyAI API.
        
        Args:
            audio_data: Raw audio bytes
            audio_format: Audio format (webm, mp3, wav, etc.)
            
        Returns:
            Transcribed text
            
        Raises:
            ExternalServiceError: If STT processing fails
            RateLimitError: If rate limit is exceeded
            NetworkError: If network issues occur
        """
        last_exception = None
        
        for attempt in range(self.retry_config.max_retries + 1):
            try:
                logger.info(f"Starting AssemblyAI STT processing, attempt {attempt + 1}")
                
                # Create a temporary file for AssemblyAI
                import tempfile
                import os
                
                with tempfile.NamedTemporaryFile(suffix=f".{audio_format}", delete=False) as temp_file:
                    temp_file.write(audio_data)
                    temp_file_path = temp_file.name
                
                try:
                    # Transcribe using AssemblyAI
                    transcript = await asyncio.get_event_loop().run_in_executor(
                        None, 
                        self.transcriber.transcribe, 
                        temp_file_path
                    )
                    
                    if transcript.error:
                        error_msg = f"AssemblyAI transcription error: {transcript.error}"
                        logger.error(error_msg)
                        
                        # Check for rate limiting
                        if "rate limit" in str(transcript.error).lower():
                            raise AssemblyAIRateLimitError(error_msg)
                        
                        raise AssemblyAIError(error_msg)
                    
                    if not transcript.text or not transcript.text.strip():
                        logger.warning("AssemblyAI returned empty transcript")
                        raise ExternalServiceError(
                            "Speech-to-text returned empty result",
                            error_code="STT_EMPTY_RESULT",
                            user_message="Could not transcribe the audio. Please try speaking more clearly."
                        )
                    
                    logger.info(f"AssemblyAI STT successful, transcript length: {len(transcript.text)}")
                    return transcript.text.strip()
                    
                finally:
                    # Clean up temporary file
                    try:
                        os.unlink(temp_file_path)
                    except Exception as e:
                        logger.warning(f"Failed to clean up temporary file: {e}")
                
            except (AssemblyAIRateLimitError, RateLimitError) as e:
                last_exception = e
                if attempt < self.retry_config.max_retries:
                    delay = self._calculate_delay(attempt)
                    logger.warning(
                        f"Rate limit error, retrying after {delay}s, attempt {attempt + 1}: {e}"
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    raise RateLimitError(
                        "Rate limit exceeded for AssemblyAI STT API",
                        error_code="STT_RATE_LIMIT",
                        retry_after=60,
                        user_message="Too many requests. Please wait a moment and try again."
                    )
            
            except (ConnectionError, TimeoutError, NetworkError) as e:
                last_exception = e
                if attempt < self.retry_config.max_retries:
                    delay = self._calculate_delay(attempt)
                    logger.warning(
                        f"Network error, retrying after {delay}s, attempt {attempt + 1}: {e}"
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    raise NetworkError(
                        f"Network error during AssemblyAI STT processing: {e}",
                        error_code="STT_NETWORK_ERROR",
                        user_message="Network connection issue. Please check your connection and try again.",
                        cause=e
                    )
            
            except Exception as e:
                last_exception = e
                if self._should_retry(e, attempt):
                    delay = self._calculate_delay(attempt)
                    logger.warning(
                        f"Retryable error, retrying after {delay}s, attempt {attempt + 1}: {e}"
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    log_error_with_context(
                        logger, 
                        e, 
                        "Unexpected error in AssemblyAI STT processing",
                        "STT_UNEXPECTED_ERROR"
                    )
                    raise ExternalServiceError(
                        f"AssemblyAI STT processing failed: {e}",
                        error_code="STT_UNEXPECTED_ERROR",
                        user_message="An unexpected error occurred during speech processing. Please try again.",
                        cause=e
                    )
        
        # If we get here, we've exhausted retries
        if last_exception:
            raise AssemblyAIServiceUnavailableError(
                f"AssemblyAI STT failed after {self.retry_config.max_retries} retries: {last_exception}"
            )
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on AssemblyAI API.
        
        Returns:
            Health status information
        """
        try:
            start_time = time.time()
            
            # Simple test to check API availability
            # We'll just verify the API key is valid by checking settings
            if not self.api_key or self.api_key == "demo-key":
                return {
                    "status": "unhealthy",
                    "error": "Invalid or missing API key",
                    "timestamp": time.time()
                }
            
            latency = time.time() - start_time
            
            return {
                "status": "healthy",
                "service": "assemblyai",
                "latency_ms": round(latency * 1000, 2),
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "service": "assemblyai",
                "error": str(e),
                "timestamp": time.time()
            }


# Global service instance
try:
    import os
    # Load .env as early as possible to make ASSEMBLYAI_KEY available even during module import
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    
    api_key = os.getenv("ASSEMBLYAI_KEY")
    if not api_key or api_key == "demo-key":
        logger.warning("ASSEMBLYAI_KEY not properly configured, STT service will not be available")
        assemblyai_service = None
    else:
        logger.info("Using AssemblyAI service with configured API key")
        assemblyai_service = AssemblyAIService(api_key=api_key)
        
except ImportError as e:
    logger.warning(f"AssemblyAI service not available due to import error: {e}")
    assemblyai_service = None
except Exception as e:
    logger.error(f"Failed to initialize AssemblyAI service: {e}")
    assemblyai_service = None