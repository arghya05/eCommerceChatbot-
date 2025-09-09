"""
Unit tests for SessionManager class.
"""
import pytest
import asyncio
import tempfile
import os
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, AsyncMock

from backend.services.session_manager import SessionManager
from backend.models.auth import AuthContext
from backend.database import DatabaseManager


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = Path(tmp.name)
    
    yield db_path
    
    # Cleanup
    if db_path.exists():
        os.unlink(db_path)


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
    
    async def test_create_session(self, session_manager, temp_db):
        """Test session creation."""
        # Initialize database for this test
        db_manager = DatabaseManager(temp_db)
        await db_manager.initialize_database()
        
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        ip = "192.168.1.1"
        user_agent = "Test Browser"
        
        # Patch the database path for this test
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
            mock_get_db.return_value.__aexit__.return_value = None
            
            session_id = await session_manager.create_session(
                user_id=user_id,
                tenant_id=tenant_id,
                ip=ip,
                user_agent=user_agent
            )
        
        assert session_id is not None
        assert len(session_id) > 20  # Should be a secure random string
        
        # Verify session was stored in database
        with patch('backend.services.session_manager.get_db_context') as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
            mock_get_db.return_value.__aexit__.return_value = None
            
            session_info = await session_manager.get_session_info(session_id)
            
        assert session_info is not None
        assert session_info["user_id"] == user_id
        assert session_info["tenant_id"] == tenant_id
        assert session_info["ip"] == ip
        assert session_info["user_agent"] == user_agent
        assert not session_info["is_expired"]
    
    async def test_validate_session_success(self, session_manager, temp_db):
        """Test successful session validation."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create session
        session_id = await session_manager.create_session(user_id, tenant_id)
        
        # Validate session
        auth_context = await session_manager.validate_session(session_id)
        
        assert auth_context is not None
        assert isinstance(auth_context, AuthContext)
        assert auth_context.user_id == user_id
        assert auth_context.tenant_id == tenant_id
        assert auth_context.session_id == session_id
    
    async def test_validate_session_invalid(self, session_manager, temp_db):
        """Test validation of invalid session."""
        # Test with non-existent session
        auth_context = await session_manager.validate_session("invalid_session_id")
        assert auth_context is None
        
        # Test with empty session ID
        auth_context = await session_manager.validate_session("")
        assert auth_context is None
        
        # Test with None session ID
        auth_context = await session_manager.validate_session(None)
        assert auth_context is None
    
    async def test_validate_session_expired(self, session_manager, temp_db):
        """Test validation of expired session."""
        # Create session manager with very short timeout
        short_timeout_manager = SessionManager(
            session_timeout_hours=0.001,  # ~3.6 seconds
            idle_timeout_hours=0.001
        )
        
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create session
        session_id = await short_timeout_manager.create_session(user_id, tenant_id)
        
        # Wait for session to expire
        await asyncio.sleep(4)
        
        # Validate expired session
        auth_context = await short_timeout_manager.validate_session(session_id)
        assert auth_context is None
    
    async def test_validate_session_idle_timeout(self, session_manager, temp_db):
        """Test session validation with idle timeout."""
        # Create session manager with short idle timeout
        idle_timeout_manager = SessionManager(
            session_timeout_hours=24,
            idle_timeout_hours=0.001  # ~3.6 seconds
        )
        
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create session
        session_id = await idle_timeout_manager.create_session(user_id, tenant_id)
        
        # Validate immediately (should work)
        auth_context = await idle_timeout_manager.validate_session(session_id)
        assert auth_context is not None
        
        # Wait for idle timeout
        await asyncio.sleep(4)
        
        # Validate after idle timeout (should fail)
        auth_context = await idle_timeout_manager.validate_session(session_id)
        assert auth_context is None
    
    async def test_invalidate_session(self, session_manager, temp_db):
        """Test session invalidation."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create session
        session_id = await session_manager.create_session(user_id, tenant_id)
        
        # Verify session exists
        auth_context = await session_manager.validate_session(session_id)
        assert auth_context is not None
        
        # Invalidate session
        result = await session_manager.invalidate_session(session_id)
        assert result is True
        
        # Verify session no longer exists
        auth_context = await session_manager.validate_session(session_id)
        assert auth_context is None
        
        # Try to invalidate again (should return False)
        result = await session_manager.invalidate_session(session_id)
        assert result is False
    
    async def test_invalidate_user_sessions(self, session_manager, temp_db):
        """Test invalidating all sessions for a user."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create multiple sessions for the same user
        session_ids = []
        for i in range(3):
            session_id = await session_manager.create_session(user_id, tenant_id)
            session_ids.append(session_id)
        
        # Create session for different user
        other_session_id = await session_manager.create_session("other_user", tenant_id)
        
        # Verify all sessions exist
        for session_id in session_ids:
            auth_context = await session_manager.validate_session(session_id)
            assert auth_context is not None
        
        auth_context = await session_manager.validate_session(other_session_id)
        assert auth_context is not None
        
        # Invalidate all sessions for the user
        count = await session_manager.invalidate_user_sessions(user_id, tenant_id)
        assert count == 3
        
        # Verify user sessions are invalidated
        for session_id in session_ids:
            auth_context = await session_manager.validate_session(session_id)
            assert auth_context is None
        
        # Verify other user's session still exists
        auth_context = await session_manager.validate_session(other_session_id)
        assert auth_context is not None
    
    async def test_cleanup_expired_sessions(self, session_manager, temp_db):
        """Test cleanup of expired sessions."""
        # Create session manager with very short timeout
        short_timeout_manager = SessionManager(
            session_timeout_hours=0.001,  # ~3.6 seconds
            idle_timeout_hours=0.001
        )
        
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create multiple sessions
        session_ids = []
        for i in range(3):
            session_id = await short_timeout_manager.create_session(user_id, tenant_id)
            session_ids.append(session_id)
        
        # Wait for sessions to expire
        await asyncio.sleep(4)
        
        # Run cleanup
        cleaned_count = await short_timeout_manager.cleanup_expired_sessions()
        assert cleaned_count == 3
        
        # Verify sessions are gone
        for session_id in session_ids:
            auth_context = await short_timeout_manager.validate_session(session_id)
            assert auth_context is None
    
    async def test_get_active_session_count(self, session_manager, temp_db):
        """Test getting active session count."""
        tenant1 = "tenant_1"
        tenant2 = "tenant_2"
        
        # Initially no active sessions
        count = await session_manager.get_active_session_count()
        assert count == 0
        
        count = await session_manager.get_active_session_count(tenant1)
        assert count == 0
        
        # Create sessions for different tenants
        await session_manager.create_session("user1", tenant1)
        await session_manager.create_session("user2", tenant1)
        await session_manager.create_session("user3", tenant2)
        
        # Check counts
        total_count = await session_manager.get_active_session_count()
        assert total_count == 3
        
        tenant1_count = await session_manager.get_active_session_count(tenant1)
        assert tenant1_count == 2
        
        tenant2_count = await session_manager.get_active_session_count(tenant2)
        assert tenant2_count == 1
    
    async def test_session_id_uniqueness(self, session_manager, temp_db):
        """Test that session IDs are unique."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create multiple sessions
        session_ids = set()
        for i in range(100):
            session_id = await session_manager.create_session(user_id, tenant_id)
            assert session_id not in session_ids, "Session ID collision detected"
            session_ids.add(session_id)
    
    async def test_session_last_seen_update(self, session_manager, temp_db):
        """Test that last_seen is updated on validation."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create session
        session_id = await session_manager.create_session(user_id, tenant_id)
        
        # Get initial session info
        initial_info = await session_manager.get_session_info(session_id)
        initial_last_seen = initial_info["last_seen"]
        
        # Wait a bit
        await asyncio.sleep(1)
        
        # Validate session (should update last_seen)
        auth_context = await session_manager.validate_session(session_id)
        assert auth_context is not None
        
        # Get updated session info
        updated_info = await session_manager.get_session_info(session_id)
        updated_last_seen = updated_info["last_seen"]
        
        # last_seen should be updated
        assert updated_last_seen > initial_last_seen
    
    async def test_cleanup_task_lifecycle(self, session_manager, temp_db):
        """Test cleanup task start/stop lifecycle."""
        # Start cleanup task
        session_manager.start_cleanup_task()
        assert session_manager._cleanup_task is not None
        assert not session_manager._cleanup_task.done()
        
        # Stop cleanup task
        await session_manager.stop_cleanup_task()
        assert session_manager._cleanup_task.done()
    
    async def test_concurrent_session_operations(self, session_manager, temp_db):
        """Test concurrent session operations."""
        user_id = "test_user_123"
        tenant_id = "test_tenant_abc"
        
        # Create multiple sessions concurrently
        tasks = []
        for i in range(10):
            task = asyncio.create_task(
                session_manager.create_session(f"{user_id}_{i}", tenant_id)
            )
            tasks.append(task)
        
        session_ids = await asyncio.gather(*tasks)
        
        # Verify all sessions were created
        assert len(session_ids) == 10
        assert len(set(session_ids)) == 10  # All unique
        
        # Validate all sessions concurrently
        validation_tasks = []
        for session_id in session_ids:
            task = asyncio.create_task(
                session_manager.validate_session(session_id)
            )
            validation_tasks.append(task)
        
        auth_contexts = await asyncio.gather(*validation_tasks)
        
        # Verify all validations succeeded
        assert all(ctx is not None for ctx in auth_contexts)
        assert len(set(ctx.session_id for ctx in auth_contexts)) == 10