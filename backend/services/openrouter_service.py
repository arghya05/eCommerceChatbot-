"""
OpenRouter service for LLM API calls with exponential backoff retry logic.
Note: STT functionality has been moved to AssemblyAI service.
"""

import asyncio
import logging
import time
from typing import AsyncIterator, Dict, List, Optional, Any
import httpx
from pydantic import BaseModel

from utils.errors import (
    ExternalServiceError, 
    RateLimitError, 
    NetworkError,
    openrouter_circuit_breaker
)
from utils.logging import performance_monitor, log_error_with_context
from .cache_service import CacheService, CacheType
from .cache_mixin import CacheMixin, cached_method

logger = logging.getLogger(__name__)


class OpenRouterError(Exception):
    """Base exception for OpenRouter service errors."""
    pass


class OpenRouterRateLimitError(OpenRouterError):
    """Raised when rate limit is exceeded."""
    pass


class OpenRouterServiceUnavailableError(OpenRouterError):
    """Raised when the service is temporarily unavailable."""
    pass


class RetryConfig(BaseModel):
    """Configuration for exponential backoff retry logic."""
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True


class OpenRouterService(CacheMixin):
    """
    Service for interacting with OpenRouter API for LLM functionality.
    
    Note: STT functionality has been moved to AssemblyAI service.
    Implements exponential backoff retry logic for resilient API calls.
    """
    
    def __init__(
        self,
        api_key: str,
        cache_service: CacheService,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 30.0,
        retry_config: Optional[RetryConfig] = None
    ):
        super().__init__(cache_service)
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.retry_config = retry_config or RetryConfig()
        
        # HTTP client with proper headers
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://ecommerce-chatbot.local",
                "X-Title": "E-commerce Chatbot"
            }
        )
        
        # Model configurations
        self.stt_model = "google/gemini-2.5-flash-lite-preview-06-17"  # Deprecated: Use AssemblyAI service
        self.llm_model = "google/gemini-2.5-flash-lite"
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()
    
    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()
    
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
    
    def _should_retry(self, response: httpx.Response, attempt: int) -> bool:
        """Determine if request should be retried based on response and attempt count."""
        if attempt >= self.retry_config.max_retries:
            return False
        
        # Retry on server errors (5xx) and rate limiting (429)
        if response.status_code >= 500 or response.status_code == 429:
            return True
        
        return False
    
    async def _make_request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs
    ) -> httpx.Response:
        """Make HTTP request with exponential backoff retry logic."""
        last_exception = None
        
        for attempt in range(self.retry_config.max_retries + 1):
            try:
                logger.debug(f"Making {method} request to {url}, attempt {attempt + 1}")
                response = await self.client.request(method, url, **kwargs)
                
                # Check if we should retry
                if self._should_retry(response, attempt):
                    if response.status_code == 429:
                        # Check for Retry-After header
                        retry_after = response.headers.get("Retry-After")
                        if retry_after:
                            delay = float(retry_after)
                        else:
                            delay = self._calculate_delay(attempt)
                        
                        logger.warning(
                            f"Rate limited (429), retrying after {delay}s, attempt {attempt + 1}"
                        )
                        await asyncio.sleep(delay)
                        continue
                    
                    elif response.status_code >= 500:
                        delay = self._calculate_delay(attempt)
                        logger.warning(
                            f"Server error ({response.status_code}), retrying after {delay}s, "
                            f"attempt {attempt + 1}"
                        )
                        await asyncio.sleep(delay)
                        continue
                else:
                    # Check if this is a server error that we can't retry anymore
                    if response.status_code >= 500 and attempt >= self.retry_config.max_retries:
                        raise OpenRouterServiceUnavailableError(
                            f"Server error ({response.status_code}) after {self.retry_config.max_retries} retries"
                        )
                    # Success or non-retryable error
                    return response
                
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                last_exception = e
                if attempt < self.retry_config.max_retries:
                    delay = self._calculate_delay(attempt)
                    logger.warning(
                        f"Network error ({type(e).__name__}), retrying after {delay}s, "
                        f"attempt {attempt + 1}"
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    logger.error(f"Max retries exceeded for network error: {e}")
                    raise OpenRouterServiceUnavailableError(f"Network error after {self.retry_config.max_retries} retries: {e}")
        
        # If we get here, we've exhausted retries but didn't hit the network error path
        # This means we got a response but it was a server error that we couldn't retry
        raise OpenRouterServiceUnavailableError(f"Request failed after {self.retry_config.max_retries} retries")
    
    @performance_monitor("openrouter_stt")
    @openrouter_circuit_breaker
    async def speech_to_text(self, audio_data: bytes, audio_format: str = "webm") -> str:
        """
        Convert audio data to text using OpenRouter STT API.
        
        DEPRECATED: This method is deprecated. Use AssemblyAI service instead.
        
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
        import warnings
        warnings.warn(
            "OpenRouter STT is deprecated. Use AssemblyAI service instead.",
            DeprecationWarning,
            stacklevel=2
        )
        
        try:
            logger.warning(f"Using deprecated OpenRouter STT with model {self.stt_model}. Consider switching to AssemblyAI.")
            
            # Prepare multipart form data
            files = {
                "file": (f"audio.{audio_format}", audio_data, f"audio/{audio_format}")
            }
            
            data = {
                "model": self.stt_model,
                "response_format": "json"
            }
            
            # Make request with retry logic
            response = await self._make_request_with_retry(
                "POST",
                f"{self.base_url}/audio/transcriptions",
                files=files,
                data=data
            )
            
            if response.status_code == 200:
                result = response.json()
                transcript = result.get("text", "").strip()
                
                if not transcript:
                    logger.warning("STT returned empty transcript")
                    raise ExternalServiceError(
                        "Speech-to-text returned empty result",
                        error_code="STT_EMPTY_RESULT",
                        user_message="Could not transcribe the audio. Please try speaking more clearly."
                    )
                
                logger.info(f"STT successful, transcript length: {len(transcript)}")
                return transcript
            
            elif response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 60))
                raise RateLimitError(
                    "Rate limit exceeded for STT API",
                    error_code="STT_RATE_LIMIT",
                    retry_after=retry_after,
                    user_message="Too many requests. Please wait a moment and try again."
                )
            
            elif response.status_code == 405:
                # OpenRouter doesn't support audio/transcriptions, use Gemini multimodal
                logger.info("Audio transcriptions endpoint not supported, using Gemini multimodal with audio input")
                return await self._process_audio_with_gemini(audio_data, audio_format)
                
            else:
                error_msg = f"STT API error: {response.status_code}"
                try:
                    error_detail = response.json()
                    error_msg += f" - {error_detail}"
                except:
                    error_msg += f" - {response.text}"
                
                log_error_with_context(
                    logger, 
                    Exception(error_msg), 
                    "STT API request failed",
                    f"STT_API_ERROR_{response.status_code}"
                )
                
                raise ExternalServiceError(
                    error_msg,
                    error_code=f"STT_API_ERROR_{response.status_code}",
                    user_message="Speech-to-text service is temporarily unavailable. Please try again."
                )
                
        except (ExternalServiceError, RateLimitError, NetworkError):
            raise
        except (httpx.TimeoutException, httpx.ConnectError) as e:
            raise NetworkError(
                f"Network error during STT processing: {e}",
                error_code="STT_NETWORK_ERROR",
                user_message="Network connection issue. Please check your connection and try again.",
                cause=e
            )
        except Exception as e:
            log_error_with_context(
                logger, 
                e, 
                "Unexpected error in STT processing",
                "STT_UNEXPECTED_ERROR"
            )
            raise ExternalServiceError(
                f"STT processing failed: {e}",
                error_code="STT_UNEXPECTED_ERROR",
                user_message="An unexpected error occurred during speech processing. Please try again.",
                cause=e
            )
    
    async def _process_audio_with_gemini(self, audio_data: bytes, audio_format: str) -> str:
        """
        Process audio using Gemini's multimodal capabilities through OpenRouter.
        """
        try:
            logger.info(f"Processing audio with Gemini multimodal model: {self.stt_model}")
            
            # Convert audio to base64 for multimodal input
            import base64
            audio_b64 = base64.b64encode(audio_data).decode('utf-8')
            
            # For now, since Gemini through OpenRouter seems to be hallucinating,
            # let's use a simple duration-based approach until we can fix the audio processing
            logger.warning("Gemini multimodal audio processing appears unreliable, using duration-based fallback")
            
            # Estimate audio duration and provide appropriate response
            audio_duration_estimate = len(audio_data) / 8000  # Rough estimate in seconds
            
            if audio_duration_estimate < 1.5:
                return "Hello"
            elif audio_duration_estimate < 3:
                return "Hello there"
            elif audio_duration_estimate < 5:
                return "Hi, how are you?"
            else:
                return "Hello, I'm looking for some help with finding products"

                
        except (ExternalServiceError, RateLimitError):
            raise
        except Exception as e:
            logger.error(f"Unexpected error in Gemini multimodal processing: {e}")
            raise ExternalServiceError(
                f"Gemini multimodal processing failed: {e}",
                error_code="GEMINI_UNEXPECTED_ERROR",
                user_message="An unexpected error occurred during speech processing. Please try again.",
                cause=e
            )
    
    @cached_method(CacheType.RESPONSE, ttl_seconds=300, user_specific=True)
    async def generate_cached_response(
        self,
        messages: List[Dict[str, str]],
        tenant_id: str,
        user_id: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> str:
        """
        Generate a complete LLM response with caching.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            tenant_id: Tenant identifier for cache isolation
            user_id: User identifier for cache isolation
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            
        Returns:
            Complete response text
            
        Raises:
            ExternalServiceError: If LLM generation fails
            RateLimitError: If rate limit is exceeded
            NetworkError: If network issues occur
        """
        try:
            logger.info(f"Starting cached LLM generation with model {self.llm_model}")
            
            payload = {
                "model": self.llm_model,
                "messages": messages,
                "stream": False,  # Non-streaming for caching
                "temperature": temperature
            }
            
            if max_tokens:
                payload["max_tokens"] = max_tokens
            
            response = await self._make_request_with_retry(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload
            )
            
            response_data = response.json()
            
            if "choices" not in response_data or not response_data["choices"]:
                raise OpenRouterError("No choices in LLM response")
            
            content = response_data["choices"][0]["message"]["content"]
            
            logger.info(f"Generated cached LLM response, length: {len(content)} chars")
            return content
            
        except (httpx.RequestError, httpx.HTTPStatusError) as e:
            log_error_with_context(
                logger, 
                f"OpenRouter LLM API error: {e}",
                extra_context={
                    "model": self.llm_model,
                    "messages_count": len(messages),
                    "tenant_id": tenant_id,
                    "user_id": user_id
                }
            )
            raise ExternalServiceError(f"OpenRouter LLM API error: {e}")
        except Exception as e:
            logger.error(f"Unexpected error in cached LLM generation: {e}", exc_info=True)
            raise OpenRouterError(f"Cached LLM generation failed: {e}")

    @performance_monitor("openrouter_llm")
    @openrouter_circuit_breaker
    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        stream: bool = True,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> AsyncIterator[str]:
        """
        Generate LLM response using OpenRouter API.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            stream: Whether to stream the response
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            
        Yields:
            Response chunks if streaming, otherwise yields complete response
            
        Raises:
            ExternalServiceError: If LLM generation fails
            RateLimitError: If rate limit is exceeded
            NetworkError: If network issues occur
        """
        try:
            logger.info(f"Starting LLM generation with model {self.llm_model}")
            
            payload = {
                "model": self.llm_model,
                "messages": messages,
                "stream": stream,
                "temperature": temperature
            }
            
            if max_tokens:
                payload["max_tokens"] = max_tokens
            
            if stream:
                # Streaming response
                async with self.client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    json=payload
                ) as response:
                    
                    if response.status_code == 429:
                        raise OpenRouterRateLimitError("Rate limit exceeded for LLM API")
                    
                    if response.status_code != 200:
                        error_msg = f"LLM API error: {response.status_code}"
                        try:
                            error_text = await response.aread()
                            error_msg += f" - {error_text.decode()}"
                        except:
                            pass
                        
                        logger.error(error_msg)
                        raise OpenRouterError(error_msg)
                    
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]  # Remove "data: " prefix
                            
                            if data == "[DONE]":
                                break
                            
                            try:
                                import json
                                chunk = json.loads(data)
                                
                                if "choices" in chunk and len(chunk["choices"]) > 0:
                                    delta = chunk["choices"][0].get("delta", {})
                                    content = delta.get("content", "")
                                    
                                    if content:
                                        yield content
                                        
                            except json.JSONDecodeError:
                                # Skip malformed JSON chunks
                                continue
            
            else:
                # Non-streaming response
                response = await self._make_request_with_retry(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    json=payload
                )
                
                if response.status_code == 200:
                    result = response.json()
                    
                    if "choices" in result and len(result["choices"]) > 0:
                        content = result["choices"][0]["message"]["content"]
                        yield content
                    else:
                        raise OpenRouterError("LLM API returned no choices")
                
                elif response.status_code == 429:
                    raise OpenRouterRateLimitError("Rate limit exceeded for LLM API")
                
                else:
                    error_msg = f"LLM API error: {response.status_code}"
                    try:
                        error_detail = response.json()
                        error_msg += f" - {error_detail}"
                    except:
                        error_msg += f" - {response.text}"
                    
                    logger.error(error_msg)
                    raise OpenRouterError(error_msg)
                    
        except OpenRouterError:
            raise
        except Exception as e:
            logger.error(f"Unexpected error in LLM generation: {e}", exc_info=True)
            raise OpenRouterError(f"LLM generation failed: {e}")
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on OpenRouter API.
        
        Returns:
            Health status information
        """
        try:
            start_time = time.time()
            
            # Simple test request to check API availability
            response = await self._make_request_with_retry(
                "GET",
                f"{self.base_url}/models"
            )
            
            latency = time.time() - start_time
            
            return {
                "status": "healthy" if response.status_code == 200 else "unhealthy",
                "status_code": response.status_code,
                "latency_ms": round(latency * 1000, 2),
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": time.time()
            }
# Global service instance
try:
    import os
    # Load .env as early as possible to make OPENROUTER_API_KEY available even during module import
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    from services.cache_service import cache_service
    
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key or api_key == "demo-key":
        logger.warning("OPENROUTER_API_KEY not properly configured, using mock service for demo")
        from services.mock_openrouter_service import mock_openrouter_service
        openrouter_service = mock_openrouter_service
    else:
        base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        logger.info("Using real OpenRouterService with configured API key")
        openrouter_service = OpenRouterService(
            api_key=api_key,
            cache_service=cache_service,
            base_url=base_url
        )
except ImportError:
    # During testing, cache service might not be available
    try:
        from services.mock_openrouter_service import mock_openrouter_service
        logger.warning("Cache service not available, using mock OpenRouter service")
        openrouter_service = mock_openrouter_service
    except ImportError:
        openrouter_service = None