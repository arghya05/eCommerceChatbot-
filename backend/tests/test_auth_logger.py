"""
Unit tests for the AuthLogger class.
"""
import pytest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from services.auth_logger import AuthLogger, AuthEventType


class TestAuthLogger:
    """Test cases for AuthLogger."""
    
    @pytest.fixture
    def temp_log_file(self):
        """Create a temporary log file for testing."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
            temp_path = f.name
        yield temp_path
        # Cleanup
        Path(temp_path).unlink(missing_ok=True)
    
    @pytest.fixture
    def auth_logger(self, temp_log_file):
        """Create an AuthLogger instance for testing."""
        return AuthLogger(log_file_path=temp_log_file)
    
    def test_log_registration_success(self, auth_logger, temp_log_file):
        """Test logging successful registration."""
        auth_logger.log_registration_attempt(
            email="test@example.com",
            tenant_id="test_tenant",
            success=True,
            user_id="test_user_id",
            ip_address="192.168.1.1"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "registration_success" in log_content
        assert "te***@example.com" in log_content  # Masked email
        assert "test_user_id" in log_content
        assert "192.168.1.1" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]  # Get JSON part
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "registration_success"
        assert log_entry["success"] is True
        assert log_entry["email"] == "te***@example.com"
        assert log_entry["user_id"] == "test_user_id"
        assert log_entry["tenant_id"] == "test_tenant"
    
    def test_log_registration_failure(self, auth_logger, temp_log_file):
        """Test logging failed registration."""
        auth_logger.log_registration_attempt(
            email="test@example.com",
            tenant_id="test_tenant",
            success=False,
            error_message="Password too weak"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "registration_failure" in log_content
        assert "Password too weak" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "registration_failure"
        assert log_entry["success"] is False
        assert log_entry["error_message"] == "Password too weak"
    
    def test_log_login_success(self, auth_logger, temp_log_file):
        """Test logging successful login."""
        auth_logger.log_login_attempt(
            email="test@example.com",
            tenant_id="test_tenant",
            success=True,
            user_id="test_user_id",
            session_id="test_session_id_12345678",
            ip_address="192.168.1.1"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "login_success" in log_content
        assert "test_ses" in log_content  # Session ID prefix
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "login_success"
        assert log_entry["success"] is True
        assert log_entry["session_id_prefix"] == "test_ses"
    
    def test_log_verification_attempt(self, auth_logger, temp_log_file):
        """Test logging email verification attempt."""
        auth_logger.log_verification_attempt(
            user_id="test_user_id",
            success=True,
            ip_address="192.168.1.1"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "email_verification_success" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "email_verification_success"
        assert log_entry["success"] is True
        assert log_entry["user_id"] == "test_user_id"
    
    def test_log_verification_expired(self, auth_logger, temp_log_file):
        """Test logging expired verification code."""
        auth_logger.log_verification_attempt(
            user_id="test_user_id",
            success=False,
            error_message="Code expired",
            code_expired=True
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "email_verification_failure" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "email_verification_failure"
        assert log_entry["success"] is False
        assert log_entry["code_expired"] is True
    
    def test_log_session_created(self, auth_logger, temp_log_file):
        """Test logging session creation."""
        auth_logger.log_session_created(
            user_id="test_user_id",
            tenant_id="test_tenant",
            session_id="test_session_id_12345678",
            ip_address="192.168.1.1"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "session_created" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "session_created"
        assert log_entry["success"] is True
        assert log_entry["session_id_prefix"] == "test_ses"
    
    def test_log_session_invalidated(self, auth_logger, temp_log_file):
        """Test logging session invalidation."""
        auth_logger.log_session_invalidated(
            user_id="test_user_id",
            tenant_id="test_tenant",
            session_id="test_session_id_12345678",
            reason="logout"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "session_invalidated" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_type"] == "session_invalidated"
        assert log_entry["success"] is True
        assert log_entry["reason"] == "logout"
    
    def test_email_masking(self, auth_logger):
        """Test email address masking for privacy."""
        # Test normal email
        log_entry = auth_logger._create_log_entry(
            event_type=AuthEventType.LOGIN_SUCCESS,
            success=True,
            email="testuser@example.com"
        )
        assert log_entry["email"] == "te***@example.com"
        
        # Test short email
        log_entry = auth_logger._create_log_entry(
            event_type=AuthEventType.LOGIN_SUCCESS,
            success=True,
            email="ab@example.com"
        )
        assert log_entry["email"] == "***@example.com"
        
        # Test invalid email format
        log_entry = auth_logger._create_log_entry(
            event_type=AuthEventType.LOGIN_SUCCESS,
            success=True,
            email="invalid_email"
        )
        assert log_entry["email"] == "***"
    
    def test_user_agent_truncation(self, auth_logger):
        """Test user agent string truncation."""
        long_user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36 Very Long Additional Information That Should Be Truncated"
        
        log_entry = auth_logger._create_log_entry(
            event_type=AuthEventType.LOGIN_SUCCESS,
            success=True,
            user_agent=long_user_agent
        )
        
        assert len(log_entry["user_agent"]) <= 103  # 100 chars + "..."
        assert log_entry["user_agent"].endswith("...")
    
    def test_log_security_event(self, auth_logger, temp_log_file):
        """Test logging security events."""
        auth_logger.log_security_event(
            event_description="Multiple failed login attempts",
            severity="high",
            user_id="test_user_id",
            ip_address="192.168.1.1"
        )
        
        # Read log file and verify content
        log_content = Path(temp_log_file).read_text()
        assert "Multiple failed login attempts" in log_content
        assert "high" in log_content
        
        # Parse JSON log entry
        log_lines = log_content.strip().split('\n')
        log_entry_json = log_lines[0].split(' | ')[-1]
        log_entry = json.loads(log_entry_json)
        
        assert log_entry["event_description"] == "Multiple failed login attempts"
        assert log_entry["severity"] == "high"
    
    def test_log_file_creation(self):
        """Test that log file and directory are created."""
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "subdir" / "auth.log"
            
            # Create logger - should create directory and file
            logger = AuthLogger(log_file_path=str(log_path))
            
            # Log something to trigger file creation
            logger.log_registration_attempt(
                email="test@example.com",
                tenant_id="test",
                success=True
            )
            
            assert log_path.parent.exists()
            assert log_path.exists()
    
    def test_get_log_file_path(self, auth_logger, temp_log_file):
        """Test getting log file path."""
        path = auth_logger.get_log_file_path()
        assert str(path) == temp_log_file