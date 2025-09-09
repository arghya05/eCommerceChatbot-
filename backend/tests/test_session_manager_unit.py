"""
Unit tests for SessionManager class with mocked database operations.
"""
import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from backend.services.session_manager import SessionManager
from backend.models.auth import AuthContext


@pytest.fixture
def session_manager():
    """Create SessionManager instance for testing."""
    return SessionManager(
        session_timeout_hours=1,
        idle_timeout_hours=0.5,
        cleanup_interval_minutes=1
    )


@pytest.mark.asyncio
class TestSessionManager:
    """Test cases for SessionManager."""
    
    async def test_create_session_success(self, session_manager):
        """Test successful session creation."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        ip = "192.168.1.1"
        user_agent = "Test Browser"
        
        # Mock database operations
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            session_id = await session_manager.create_session(
                user_id=user_id,
                tenant_id=tenant_id,
                ip=ip,
                user_agent=user_agent
            )
        
        assert session_id is not None
        assert len(session_id) > 20  # Should be a secure random string
        
        # Verify database operations were called
        mock_db.execute.assert_called_once()
        mock_db.commit.assert_called_once()
        
        # Verify the SQL and parameters
        call_args = mock_db.execute.call_args
        sql = call_args[0][0]
        params = call_args[0][1]
        
        assert "INSERT INTO sessions" in sql
        assert params[1] == user_id  # user_id
        assert params[2] == tenant_id  # tenant_id
        assert params[3] == ip  # ip
        assert params[4] == user_agent  # user_agent
    
    async def test_validate_session_success(self, session_manager):
        """Test successful session validation."""
        session_id = "test_session_123"
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Mock database response
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = (
            user_id, 
            tenant_id, 
            datetime.utcnow().isoformat() + 'Z',  # last_seen
            (datetime.utcnow() + timedelta(hours=1)).isoformat() + 'Z'  # expires_at
        )
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            auth_context = await session_manager.validate_session(session_id)
        
        assert auth_context is not None
        assert isinstance(auth_context, AuthContext)
        assert auth_context.user_id == user_id
        assert auth_context.tenant_id == tenant_id
        assert auth_context.session_id == session_id
        
        # Verify database operations
        assert mock_db.execute.call_count == 2  # SELECT + UPDATE last_seen
        mock_db.commit.assert_called_once()
    
    async def test_validate_session_not_found(self, session_manager):
        """Test validation of non-existent session."""
        session_id = "non_existent_session"
        
        # Mock database response - no session found
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = None
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            auth_context = await session_manager.validate_session(session_id)
        
        assert auth_context is None
    
    async def test_validate_session_idle_timeout(self, session_manager):
        """Test session validation with idle timeout."""
        session_id = "test_session_123"
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Mock database response with old last_seen (beyond idle timeout)
        old_last_seen = datetime.utcnow() - timedelta(hours=2)
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = (
            user_id, 
            tenant_id, 
            old_last_seen.isoformat() + 'Z',  # last_seen (old)
            (datetime.utcnow() + timedelta(hours=1)).isoformat() + 'Z'  # expires_at (future)
        )
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            auth_context = await session_manager.validate_session(session_id)
        
        assert auth_context is None
        
        # Should have called DELETE to invalidate the session
        delete_call_found = any(
            "DELETE FROM sessions" in str(call) 
            for call in mock_db.execute.call_args_list
        )
        assert delete_call_found
    
    async def test_invalidate_session_success(self, session_manager):
        """Test successful session invalidation."""
        session_id = "test_session_123"
        
        # Mock database response
        mock_cursor = AsyncMock()
        mock_cursor.rowcount = 1  # One row deleted
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            result = await session_manager.invalidate_session(session_id)
        
        assert result is True
        
        # Verify database operations
        mock_db.execute.assert_called_once()
        mock_db.commit.assert_called_once()
        
        # Verify DELETE SQL
        call_args = mock_db.execute.call_args
        sql = call_args[0][0]
        assert "DELETE FROM sessions" in sql
    
    async def test_invalidate_session_not_found(self, session_manager):
        """Test invalidation of non-existent session."""
        session_id = "non_existent_session"
        
        # Mock database response - no rows deleted
        mock_cursor = AsyncMock()
        mock_cursor.rowcount = 0
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            result = await session_manager.invalidate_session(session_id)
        
        assert result is False
    
    async def test_invalidate_user_sessions(self, session_manager):
        """Test invalidating all sessions for a user."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Mock database response - 3 sessions deleted
        mock_cursor = AsyncMock()
        mock_cursor.rowcount = 3
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            count = await session_manager.invalidate_user_sessions(user_id, tenant_id)
        
        assert count == 3
        
        # Verify database operations
        mock_db.execute.assert_called_once()
        mock_db.commit.assert_called_once()
        
        # Verify SQL parameters
        call_args = mock_db.execute.call_args
        sql = call_args[0][0]
        params = call_args[0][1]
        
        assert "DELETE FROM sessions" in sql
        assert "user_id = ? AND tenant_id = ?" in sql
        assert params == (user_id, tenant_id)
    
    async def test_cleanup_expired_sessions(self, session_manager):
        """Test cleanup of expired sessions."""
        # Mock database response - 5 sessions cleaned
        mock_cursor = AsyncMock()
        mock_cursor.rowcount = 5
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        mock_db.commit = AsyncMock()
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            count = await session_manager.cleanup_expired_sessions()
        
        assert count == 5
        
        # Verify database operations
        mock_db.execute.assert_called_once()
        mock_db.commit.assert_called_once()
        
        # Verify cleanup SQL
        call_args = mock_db.execute.call_args
        sql = call_args[0][0]
        assert "DELETE FROM sessions" in sql
        assert "expires_at <= ?" in sql
        assert "last_seen <= ?" in sql
    
    async def test_get_session_info_success(self, session_manager):
        """Test getting session information."""
        session_id = "test_session_123"
        
        # Mock database response
        session_data = (
            "user123",
            "tenant123", 
            "192.168.1.1",
            "Test Browser",
            "2024-01-01T00:00:00Z",
            "2024-01-01T01:00:00Z",
            "2024-01-02T00:00:00Z"
        )
        
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = session_data
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            session_info = await session_manager.get_session_info(session_id)
        
        assert session_info is not None
        assert session_info["user_id"] == "user123"
        assert session_info["tenant_id"] == "tenant123"
        assert session_info["ip"] == "192.168.1.1"
        assert session_info["user_agent"] == "Test Browser"
        assert session_info["created_at"] == "2024-01-01T00:00:00Z"
        assert session_info["last_seen"] == "2024-01-01T01:00:00Z"
        assert session_info["expires_at"] == "2024-01-02T00:00:00Z"
        assert session_info["is_expired"] is False  # Future expiry
    
    async def test_get_session_info_not_found(self, session_manager):
        """Test getting info for non-existent session."""
        session_id = "non_existent_session"
        
        # Mock database response - no session found
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = None
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            session_info = await session_manager.get_session_info(session_id)
        
        assert session_info is None
    
    async def test_get_active_session_count(self, session_manager):
        """Test getting active session count."""
        tenant_id = "test_tenant"
        
        # Mock database response
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = (5,)  # 5 active sessions
        
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_cursor
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            count = await session_manager.get_active_session_count(tenant_id)
        
        assert count == 5
        
        # Verify SQL includes tenant filter
        call_args = mock_db.execute.call_args
        sql = call_args[0][0]
        params = call_args[0][1]
        
        assert "COUNT(*)" in sql
        assert "tenant_id = ?" in sql
        assert tenant_id in params
    
    def test_generate_session_id_uniqueness(self, session_manager):
        """Test that session IDs are unique."""
        session_ids = set()
        
        for _ in range(100):
            session_id = session_manager._generate_session_id()
            assert session_id not in session_ids, "Session ID collision detected"
            assert len(session_id) > 20, "Session ID too short"
            session_ids.add(session_id)
    
    def test_hash_session_id(self, session_manager):
        """Test session ID hashing."""
        session_id = "test_session_123"
        
        hash1 = session_manager._hash_session_id(session_id)
        hash2 = session_manager._hash_session_id(session_id)
        
        # Same input should produce same hash
        assert hash1 == hash2
        
        # Hash should be different from original
        assert hash1 != session_id
        
        # Hash should be hex string
        assert len(hash1) == 64  # SHA256 hex length
        assert all(c in '0123456789abcdef' for c in hash1)
    
    async def test_cleanup_task_lifecycle(self, session_manager):
        """Test cleanup task start/stop lifecycle."""
        # Initially no task
        assert session_manager._cleanup_task is None
        
        # Start cleanup task
        session_manager.start_cleanup_task()
        assert session_manager._cleanup_task is not None
        assert not session_manager._cleanup_task.done()
        
        # Stop cleanup task
        await session_manager.stop_cleanup_task()
        assert session_manager._cleanup_task.done()
    
    async def test_error_handling_in_create_session(self, session_manager):
        """Test error handling in session creation."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Mock database error
        mock_db = AsyncMock()
        mock_db.execute.side_effect = Exception("Database error")
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            with pytest.raises(Exception, match="Database error"):
                await session_manager.create_session(user_id, tenant_id)
    
    async def test_error_handling_in_validate_session(self, session_manager):
        """Test error handling in session validation."""
        session_id = "test_session_123"
        
        # Mock database error
        mock_db = AsyncMock()
        mock_db.execute.side_effect = Exception("Database error")
        
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_db
            mock_get_db.return_value.__aexit__.return_value = None
            
            # Should return None on error, not raise
            auth_context = await session_manager.validate_session(session_id)
            assert auth_context is None