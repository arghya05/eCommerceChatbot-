"""
Voice-to-text API endpoint for audio processing using AssemblyAI.
"""
import logging
import os
from typing import Optional
from io import BytesIO

from fastapi import APIRouter, Request, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from services.assemblyai_service import assemblyai_service, AssemblyAIError, AssemblyAIRateLimitError, AssemblyAIServiceUnavailableError
from middleware.auth_middleware import get_auth_context
from models.auth import AuthContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["voice"])


class VoiceToTextRequest(BaseModel):
    """Voice-to-text request model for validation."""
    audio_format: Optional[str] = "webm"


class VoiceToTextResponse(BaseModel):
    """Voice-to-text response model."""
    success: bool
    transcript: Optional[str] = None
    error_code: Optional[str] = None
    message: Optional[str] = None
    request_id: Optional[str] = None


# Supported audio formats and their MIME types
SUPPORTED_AUDIO_FORMATS = {
    "webm": ["audio/webm", "audio/webm;codecs=opus"],
    "mp3": ["audio/mpeg", "audio/mp3"],
    "wav": ["audio/wav", "audio/wave"],
    "m4a": ["audio/m4a", "audio/mp4"],
    "ogg": ["audio/ogg"],
    "flac": ["audio/flac"]
}

# Maximum file size (10MB)
MAX_FILE_SIZE = 10 * 1024 * 1024


def _validate_audio_file(file: UploadFile) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Validate uploaded audio file.
    
    Args:
        file: Uploaded file object
        
    Returns:
        Tuple of (is_valid, error_code, error_message)
    """
    # Check if file exists
    if not file:
        return False, "MISSING_FILE", "No audio file provided"
    
    # Check file size
    if hasattr(file, 'size') and file.size and file.size > MAX_FILE_SIZE:
        return False, "FILE_TOO_LARGE", f"File size exceeds maximum limit of {MAX_FILE_SIZE // (1024*1024)}MB"
    
    # Check content type
    content_type = file.content_type
    if not content_type:
        return False, "INVALID_CONTENT_TYPE", "Content type not specified"
    
    # Validate against supported formats
    supported_format = None
    for format_name, mime_types in SUPPORTED_AUDIO_FORMATS.items():
        if content_type.lower() in [mt.lower() for mt in mime_types]:
            supported_format = format_name
            break
    
    if not supported_format:
        supported_types = ", ".join([f"{fmt} ({', '.join(types)})" for fmt, types in SUPPORTED_AUDIO_FORMATS.items()])
        return False, "UNSUPPORTED_FORMAT", f"Unsupported audio format. Supported formats: {supported_types}"
    
    # Check filename extension if available
    if file.filename:
        file_ext = file.filename.lower().split('.')[-1] if '.' in file.filename else ""
        if file_ext and file_ext not in SUPPORTED_AUDIO_FORMATS:
            logger.warning(f"File extension '{file_ext}' doesn't match content type '{content_type}'")
    
    return True, None, None


def _get_audio_format_from_content_type(content_type: str) -> str:
    """
    Get audio format from content type.
    
    Args:
        content_type: MIME content type
        
    Returns:
        Audio format string
    """
    for format_name, mime_types in SUPPORTED_AUDIO_FORMATS.items():
        if content_type.lower() in [mt.lower() for mt in mime_types]:
            return format_name
    
    # Default fallback
    return "webm"


async def _save_audio_for_analysis(audio_data: bytes, content_type: str, request_id: str) -> None:
    """
    Save audio file for analysis purposes.
    
    Args:
        audio_data: Raw audio bytes
        content_type: MIME content type
        request_id: Request identifier for filename
    """
    try:
        import os
        from datetime import datetime
        
        # Create audio analysis directory
        audio_dir = "audio_recordings"
        os.makedirs(audio_dir, exist_ok=True)
        
        # Determine file extension from content type
        extension_map = {
            "audio/webm": "webm",
            "audio/webm;codecs=opus": "webm", 
            "audio/mp3": "mp3",
            "audio/mpeg": "mp3",
            "audio/wav": "wav",
            "audio/wave": "wav",
            "audio/m4a": "m4a",
            "audio/mp4": "m4a",
            "audio/ogg": "ogg",
            "audio/flac": "flac"
        }
        
        extension = extension_map.get(content_type.lower(), "webm")
        
        # Create filename with timestamp and request ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"voice_{timestamp}_{request_id[:8]}.{extension}"
        filepath = os.path.join(audio_dir, filename)
        
        # Save audio file
        with open(filepath, "wb") as f:
            f.write(audio_data)
        
        logger.info(f"Saved audio file for analysis: {filepath} ({len(audio_data)} bytes)")
        
    except Exception as e:
        logger.warning(f"Failed to save audio file for analysis: {e}")
        # Don't fail the request if saving fails


@router.post("/voice-to-text", response_model=VoiceToTextResponse)
async def voice_to_text(
    request: Request,
    file: UploadFile = File(..., description="Audio file to transcribe")
) -> VoiceToTextResponse:
    """
    Convert audio file to text using OpenRouter STT API.
    
    Args:
        request: FastAPI request object
        file: Uploaded audio file
        auth_context: Current authentication context
        
    Returns:
        Voice-to-text response with transcript
        
    Raises:
        HTTPException: If processing fails
    """
    request_id = getattr(request.state, 'request_id', 'unknown')
    
    # Create demo auth context for voice service
    import time
    auth_context = AuthContext(
        user_id="demo_user",
        tenant_id="demo_tenant",
        session_id=f"demo_session_{int(time.time())}"
    )
    
    try:
        logger.info(f"Processing voice-to-text request for user {auth_context.user_id}, tenant {auth_context.tenant_id}")
        
        # Validate audio file
        is_valid, error_code, error_message = _validate_audio_file(file)
        if not is_valid:
            logger.warning(f"Audio file validation failed: {error_message}")
            return VoiceToTextResponse(
                success=False,
                error_code=error_code,
                message=error_message,
                request_id=request_id
            )
        
        # Read audio data
        try:
            audio_data = await file.read()
            
            # Save audio file for analysis
            await _save_audio_for_analysis(audio_data, file.content_type, request_id)
            
            # Check actual file size after reading
            if len(audio_data) > MAX_FILE_SIZE:
                return VoiceToTextResponse(
                    success=False,
                    error_code="FILE_TOO_LARGE",
                    message=f"File size exceeds maximum limit of {MAX_FILE_SIZE // (1024*1024)}MB",
                    request_id=request_id
                )
            
            # Check for empty file
            if len(audio_data) == 0:
                return VoiceToTextResponse(
                    success=False,
                    error_code="EMPTY_FILE",
                    message="Audio file is empty",
                    request_id=request_id
                )
                
        except Exception as e:
            logger.error(f"Error reading audio file: {e}", exc_info=True)
            return VoiceToTextResponse(
                success=False,
                error_code="FILE_READ_ERROR",
                message="Failed to read audio file",
                request_id=request_id
            )
        
        # Determine audio format
        audio_format = _get_audio_format_from_content_type(file.content_type)
        
        logger.info(f"Processing {len(audio_data)} bytes of {audio_format} audio for STT")
        
        # Check AssemblyAI service availability
        if not assemblyai_service:
            api_key = os.getenv("ASSEMBLYAI_KEY")
            if not api_key:
                logger.error("ASSEMBLYAI_KEY environment variable not set")
                return VoiceToTextResponse(
                    success=False,
                    error_code="SERVICE_CONFIGURATION_ERROR",
                    message="Speech-to-text service is not properly configured",
                    request_id=request_id
                )
        
        # Process STT with AssemblyAI
        try:
            transcript = await assemblyai_service.speech_to_text(
                audio_data=audio_data,
                audio_format=audio_format
            )
            
            logger.info(f"AssemblyAI STT successful for user {auth_context.user_id}, transcript length: {len(transcript)}")
            
            return VoiceToTextResponse(
                success=True,
                transcript=transcript,
                request_id=request_id
            )
            
        except AssemblyAIRateLimitError as e:
            logger.warning(f"AssemblyAI STT rate limit exceeded: {e}")
            return VoiceToTextResponse(
                success=False,
                error_code="RATE_LIMIT_EXCEEDED",
                message="Speech-to-text service rate limit exceeded. Please try again later.",
                request_id=request_id
            )
            
        except AssemblyAIServiceUnavailableError as e:
            logger.error(f"AssemblyAI STT service unavailable: {e}")
            return VoiceToTextResponse(
                success=False,
                error_code="SERVICE_UNAVAILABLE",
                message="Speech-to-text service is temporarily unavailable. Please try again later.",
                request_id=request_id
            )
            
        except AssemblyAIError as e:
            logger.error(f"AssemblyAI STT processing error: {e}")
            return VoiceToTextResponse(
                success=False,
                error_code="STT_PROCESSING_ERROR",
                message="Failed to process audio. Please check the audio format and try again.",
                request_id=request_id
            )
            
    except Exception as e:
        logger.error(f"Unexpected error in voice-to-text processing: {e}", exc_info=True)
        return VoiceToTextResponse(
            success=False,
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected error occurred while processing your request",
            request_id=request_id
        )


@router.get("/voice-to-text/health")
async def voice_to_text_health_check() -> dict:
    """
    Health check endpoint for voice-to-text service.
    
    Args:
        auth_context: Current authentication context
        
    Returns:
        Health status information
    """
    try:
        # Check AssemblyAI service configuration
        api_key = os.getenv("ASSEMBLYAI_KEY")
        
        if not api_key:
            return {
                "status": "unhealthy",
                "error": "ASSEMBLYAI_KEY not configured",
                "timestamp": "2024-01-01T00:00:00Z"
            }
        
        if not assemblyai_service:
            return {
                "status": "unhealthy",
                "error": "AssemblyAI service not initialized",
                "timestamp": "2024-01-01T00:00:00Z"
            }
        
        # Perform health check
        health_status = await assemblyai_service.health_check()
        
        return {
            "status": health_status["status"],
            "assemblyai_status": health_status,
            "supported_formats": list(SUPPORTED_AUDIO_FORMATS.keys()),
            "max_file_size_mb": MAX_FILE_SIZE // (1024 * 1024),
            "timestamp": "2024-01-01T00:00:00Z"
        }
        
    except Exception as e:
        logger.error(f"Voice-to-text health check failed: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": "2024-01-01T00:00:00Z"
        }


@router.get("/voice-to-text/formats")
async def get_supported_formats() -> dict:
    """
    Get list of supported audio formats.
    
    Returns:
        Supported audio formats and their MIME types
    """
    return {
        "supported_formats": SUPPORTED_AUDIO_FORMATS,
        "max_file_size_mb": MAX_FILE_SIZE // (1024 * 1024),
        "max_file_size_bytes": MAX_FILE_SIZE
    }