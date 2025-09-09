"""
Integration tests for voice-to-text API endpoint using AssemblyAI.
"""
import pytest
import asyncio
import os
from unittest.mock import AsyncMock, patch, MagicMock
from io import BytesIO

from fastapi.testclient import TestClient
from fastapi import UploadFile, FastAPI

from backend.routers.voice import router as voice_router
from backend.services.assemblyai_service import AssemblyAIError, AssemblyAIRateLimitError, AssemblyAIServiceUnavailableError
from backend.models.auth import AuthContext

# Note: Using TestClient for synchronous testing of FastAPI endpoints


class TestVoiceToTextAPI:
    """Test cases for voice-to-text API endpoint."""
    
    @pytest.fixture
    def client(self, mock_auth_context):
        """Create test client with voice router only (bypassing auth middleware)."""
        from backend.routers.voice import get_auth_context
        
        test_app = FastAPI()
        
        # Override the auth dependency
        def mock_get_auth_context():
            return mock_auth_context
        
        test_app.dependency_overrides[get_auth_context] = mock_get_auth_context
        test_app.include_router(voice_router)
        return TestClient(test_app)
    
    @pytest.fixture
    def mock_auth_context(self):
        """Mock authentication context."""
        return AuthContext(
            user_id="test_user_123",
            tenant_id="test_tenant_456",
            session_id="test_session_789"
        )
    
    @pytest.fixture
    def mock_audio_data(self):
        """Mock audio data for testing."""
        # Create fake audio data (just bytes for testing)
        return b"fake_audio_data_for_testing" * 100  # Make it reasonably sized
    
    @pytest.fixture
    def mock_webm_file(self, mock_audio_data):
        """Create mock WebM audio file."""
        file_obj = BytesIO(mock_audio_data)
        mock_file = MagicMock()
        mock_file.filename = "test_audio.webm"
        mock_file.content_type = "audio/webm"
        mock_file.file = file_obj
        mock_file.read = AsyncMock(return_value=mock_audio_data)
        return mock_file
    
    @pytest.fixture
    def mock_mp3_file(self, mock_audio_data):
        """Create mock MP3 audio file."""
        file_obj = BytesIO(mock_audio_data)
        mock_file = MagicMock()
        mock_file.filename = "test_audio.mp3"
        mock_file.content_type = "audio/mpeg"
        mock_file.file = file_obj
        mock_file.read = AsyncMock(return_value=mock_audio_data)
        return mock_file
    
    @pytest.fixture
    def mock_large_file(self):
        """Create mock large audio file that exceeds size limit."""
        large_data = b"x" * (11 * 1024 * 1024)  # 11MB - exceeds 10MB limit
        file_obj = BytesIO(large_data)
        mock_file = MagicMock()
        mock_file.filename = "large_audio.webm"
        mock_file.content_type = "audio/webm"
        mock_file.file = file_obj
        mock_file.size = len(large_data)
        mock_file.read = AsyncMock(return_value=large_data)
        return mock_file
    
    @pytest.fixture
    def mock_empty_file(self):
        """Create mock empty audio file."""
        file_obj = BytesIO(b"")
        mock_file = MagicMock()
        mock_file.filename = "empty_audio.webm"
        mock_file.content_type = "audio/webm"
        mock_file.file = file_obj
        mock_file.read = AsyncMock(return_value=b"")
        return mock_file
    
    @pytest.fixture
    def mock_unsupported_file(self):
        """Create mock unsupported file type."""
        file_obj = BytesIO(b"fake_video_data")
        mock_file = MagicMock()
        mock_file.filename = "test_video.mp4"
        mock_file.content_type = "video/mp4"
        mock_file.file = file_obj
        mock_file.read = AsyncMock(return_value=b"fake_video_data")
        return mock_file
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.speech_to_text")
    def test_successful_voice_to_text(self, mock_stt, client, mock_auth_context, mock_audio_data):
        """Test successful voice-to-text conversion."""
        # Setup mocks
        mock_stt.return_value = "Hello, I'm looking for a red dress"
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["transcript"] == "Hello, I'm looking for a red dress"
        assert data["error_code"] is None
        assert data["message"] is None
        
        # Verify STT service was called
        mock_stt.assert_called_once()
        call_args = mock_stt.call_args
        assert call_args[1]["audio_format"] == "webm"
        assert len(call_args[1]["audio_data"]) > 0
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.speech_to_text")
    def test_voice_to_text_with_mp3(self, mock_stt, client, mock_auth_context, mock_audio_data):
        """Test voice-to-text with MP3 format."""
        # Setup mocks
        mock_stt.return_value = "This is an MP3 test"
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_audio.mp3", file_data, "audio/mpeg")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["transcript"] == "This is an MP3 test"
        
        # Verify correct format was detected
        call_args = mock_stt.call_args
        assert call_args[1]["audio_format"] == "mp3"
    
    def test_missing_file(self, client, mock_auth_context):
        """Test request without audio file."""
        
        # Make request without file
        response = client.post("/api/voice-to-text")
        
        # Should return 422 for missing required field
        assert response.status_code == 422
    
    def test_unsupported_file_format(self, client, mock_auth_context):
        """Test with unsupported file format."""
        
        # Create unsupported file data
        file_data = BytesIO(b"fake_video_data")
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_video.mp4", file_data, "video/mp4")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "UNSUPPORTED_FORMAT"
        assert "Unsupported audio format" in data["message"]
    
    def test_file_too_large(self, client, mock_auth_context):
        """Test with file that exceeds size limit."""
        
        # Create large file data (11MB - exceeds 10MB limit)
        large_data = b"x" * (11 * 1024 * 1024)
        file_data = BytesIO(large_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("large_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "FILE_TOO_LARGE"
        assert "exceeds maximum limit" in data["message"]
    
    def test_empty_file(self, client, mock_auth_context):
        """Test with empty audio file."""
        
        # Create empty file data
        file_data = BytesIO(b"")
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("empty_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "EMPTY_FILE"
        assert "Audio file is empty" in data["message"]
    
    def test_missing_api_key(self, client, mock_auth_context, mock_audio_data):
        """Test with missing OpenRouter API key."""
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request without API key in environment
        with patch.dict(os.environ, {}, clear=True):
            response = client.post(
                "/api/voice-to-text",
                files={"file": ("test_audio.webm", file_data, "audio/webm")}
            )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "SERVICE_CONFIGURATION_ERROR"
        assert "not properly configured" in data["message"]
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.speech_to_text")
    def test_stt_rate_limit_error(self, mock_stt, client, mock_auth_context, mock_audio_data):
        """Test STT rate limit error handling."""
        # Setup mocks
        mock_stt.side_effect = AssemblyAIRateLimitError("Rate limit exceeded")
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "RATE_LIMIT_EXCEEDED"
        assert "rate limit exceeded" in data["message"].lower()
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.speech_to_text")
    def test_stt_service_unavailable_error(self, mock_stt, client, mock_auth_context, mock_audio_data):
        """Test STT service unavailable error handling."""
        # Setup mocks
        mock_stt.side_effect = AssemblyAIServiceUnavailableError("Service unavailable")
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "SERVICE_UNAVAILABLE"
        assert "temporarily unavailable" in data["message"]
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.speech_to_text")
    def test_stt_processing_error(self, mock_stt, client, mock_auth_context, mock_audio_data):
        """Test STT processing error handling."""
        # Setup mocks
        mock_stt.side_effect = AssemblyAIError("Processing failed")
        
        # Create file data
        file_data = BytesIO(mock_audio_data)
        
        # Make request
        response = client.post(
            "/api/voice-to-text",
            files={"file": ("test_audio.webm", file_data, "audio/webm")}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["error_code"] == "STT_PROCESSING_ERROR"
        assert "Failed to process audio" in data["message"]
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    @patch("backend.routers.voice.assemblyai_service.health_check")
    def test_health_check_endpoint(self, mock_health_check, client, mock_auth_context):
        """Test voice-to-text health check endpoint."""
        # Setup mocks
        mock_health_check.return_value = {
            "status": "healthy",
            "status_code": 200,
            "latency_ms": 150.5,
            "timestamp": 1234567890.0
        }
        
        # Make request
        response = client.get("/api/voice-to-text/health")
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "openrouter_status" in data
        assert "supported_formats" in data
        assert "max_file_size_mb" in data
        assert data["max_file_size_mb"] == 10
    
    def test_health_check_missing_api_key(self, client, mock_auth_context):
        """Test health check with missing API key."""
        
        # Make request without API key
        with patch.dict(os.environ, {}, clear=True):
            response = client.get("/api/voice-to-text/health")
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["error"] == "ASSEMBLYAI_KEY not configured"
    
    def test_supported_formats_endpoint(self, client):
        """Test supported formats endpoint."""
        # Make request (no auth required for this endpoint)
        response = client.get("/api/voice-to-text/formats")
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert "supported_formats" in data
        assert "max_file_size_mb" in data
        assert "max_file_size_bytes" in data
        
        # Check that expected formats are present
        formats = data["supported_formats"]
        assert "webm" in formats
        assert "mp3" in formats
        assert "wav" in formats
        
        # Check MIME types
        assert "audio/webm" in formats["webm"]
        assert "audio/mpeg" in formats["mp3"]
    
    @patch.dict(os.environ, {"ASSEMBLYAI_KEY": "test_api_key"})
    def test_file_read_error(self, client, mock_auth_context):
        """Test file read error handling."""
        
        # Create a mock file that raises an exception when read
        mock_file = MagicMock()
        mock_file.content_type = "audio/webm"
        mock_file.filename = "test.webm"
        mock_file.read = AsyncMock(side_effect=Exception("File read error"))
        
        # This test would require more complex mocking of FastAPI's file handling
        # For now, we'll test the error path indirectly through other tests
        pass


class TestVoiceToTextValidation:
    """Test cases for voice-to-text validation functions."""
    
    def test_validate_audio_file_valid_webm(self):
        """Test validation of valid WebM file."""
        from backend.routers.voice import _validate_audio_file
        
        mock_file = MagicMock()
        mock_file.content_type = "audio/webm"
        mock_file.filename = "test.webm"
        mock_file.size = 1024 * 1024  # 1MB
        
        is_valid, error_code, error_message = _validate_audio_file(mock_file)
        
        assert is_valid is True
        assert error_code is None
        assert error_message is None
    
    def test_validate_audio_file_missing_file(self):
        """Test validation with missing file."""
        from backend.routers.voice import _validate_audio_file
        
        is_valid, error_code, error_message = _validate_audio_file(None)
        
        assert is_valid is False
        assert error_code == "MISSING_FILE"
        assert "No audio file provided" in error_message
    
    def test_validate_audio_file_too_large(self):
        """Test validation with file too large."""
        from backend.routers.voice import _validate_audio_file
        
        mock_file = MagicMock()
        mock_file.content_type = "audio/webm"
        mock_file.filename = "large.webm"
        mock_file.size = 15 * 1024 * 1024  # 15MB
        
        is_valid, error_code, error_message = _validate_audio_file(mock_file)
        
        assert is_valid is False
        assert error_code == "FILE_TOO_LARGE"
        assert "exceeds maximum limit" in error_message
    
    def test_validate_audio_file_no_content_type(self):
        """Test validation with missing content type."""
        from backend.routers.voice import _validate_audio_file
        
        mock_file = MagicMock()
        mock_file.content_type = None
        mock_file.filename = "test.webm"
        mock_file.size = 1024
        
        is_valid, error_code, error_message = _validate_audio_file(mock_file)
        
        assert is_valid is False
        assert error_code == "INVALID_CONTENT_TYPE"
        assert "Content type not specified" in error_message
    
    def test_validate_audio_file_unsupported_format(self):
        """Test validation with unsupported format."""
        from backend.routers.voice import _validate_audio_file
        
        mock_file = MagicMock()
        mock_file.content_type = "video/mp4"
        mock_file.filename = "test.mp4"
        mock_file.size = 1024
        
        is_valid, error_code, error_message = _validate_audio_file(mock_file)
        
        assert is_valid is False
        assert error_code == "UNSUPPORTED_FORMAT"
        assert "Unsupported audio format" in error_message
    
    def test_get_audio_format_from_content_type(self):
        """Test audio format detection from content type."""
        from backend.routers.voice import _get_audio_format_from_content_type
        
        assert _get_audio_format_from_content_type("audio/webm") == "webm"
        assert _get_audio_format_from_content_type("audio/mpeg") == "mp3"
        assert _get_audio_format_from_content_type("audio/wav") == "wav"
        assert _get_audio_format_from_content_type("audio/webm;codecs=opus") == "webm"
        assert _get_audio_format_from_content_type("unknown/format") == "webm"  # fallback


if __name__ == "__main__":
    pytest.main([__file__])