"""
Unit tests for database operations and connection utilities.
"""
import pytest
import pytest_asyncio
import tempfile
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

from backend.database import DatabaseManager, get_db_context
from backend.migrations import MigrationManager
from backend.models.auth import User, Session, Conversation


@pytest_asyncio.fixture
async def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
        db_path = Path(tmp.name)
    
    db_manager = DatabaseManager(db_path)
    await db_manager.initialize_database()
    
    yield db_manager
    
    # Cleanup
    if db_path.exists():
        db_path.unlink()


@pytest.fixture
def temp_db_sync():
    """Create a temporary database for synchronous testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
        db_path = Path(tmp.name)
    
    db_manager = DatabaseManager(db_path)
    
    yield db_manager
    
    # Cleanup
    if db_path.exists():
        db_path.unlink()


class TestDatabaseManager:
    """Test DatabaseManager functionality."""
    
    @pytest.mark.asyncio
    async def test_database_initialization(self, temp_db):
        """Test database initialization creates required tables."""
        async with temp_db.get_connection_context() as db:
            # Check that tables exist
            cursor = await db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            tables = [row[0] for row in await cursor.fetchall()]
            
            expected_tables = ['migrations', 'users', 'sessions', 'conversations']
            for table in expected_tables:
                assert table in tables
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, temp_db):
        """Test database health check with healthy database."""
        result = await temp_db.health_check()
        assert result is True
    
    @pytest.mark.asyncio
    async def test_health_check_failure(self):
        """Test database health check with corrupted database."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
            db_path = Path(tmp.name)
            # Write invalid data to create a corrupted database file
            tmp.write(b"invalid database content")
            tmp.flush()
        
        try:
            db_manager = DatabaseManager(db_path)
            # Override to prevent directory creation
            db_manager.db_path = db_path
            result = await db_manager.health_check()
            assert result is False
        finally:
            if db_path.exists():
                db_path.unlink()
    
    @pytest.mark.asyncio
    async def test_connection_context_manager(self, temp_db):
        """Test database connection context manager."""
        async with temp_db.get_connection_context() as db:
            cursor = await db.execute("SELECT 1")
            result = await cursor.fetchone()
            assert result[0] == 1
    
    def test_sync_connection(self, temp_db_sync):
        """Test synchronous database connection."""
        conn = temp_db_sync.get_sync_connection()
        cursor = conn.execute("SELECT 1")
        result = cursor.fetchone()
        assert result[0] == 1
        conn.close()


class TestMigrationManager:
    """Test migration management functionality."""
    
    def test_migration_status_empty_db(self, temp_db_sync):
        """Test migration status on empty database."""
        migration_manager = MigrationManager(temp_db_sync.db_path)
        status = migration_manager.get_migration_status()
        
        assert status['current_version'] == 0
        assert status['latest_version'] > 0
        assert len(status['applied_migrations']) == 0
        assert len(status['pending_migrations']) > 0
    
    @pytest.mark.asyncio
    async def test_apply_migrations(self, temp_db):
        """Test applying migrations."""
        status_before = temp_db.migration_manager.get_migration_status()
        current_version_before = status_before['current_version']
        
        await temp_db.apply_migrations()
        
        status_after = temp_db.migration_manager.get_migration_status()
        current_version_after = status_after['current_version']
        
        # Since temp_db fixture already initializes the database, migrations are already applied
        # So we check that the version is at least the expected version
        assert current_version_after >= current_version_before
        assert len(status_after['pending_migrations']) == 0
        assert current_version_after > 0  # Should have at least version 1
    
    @pytest.mark.asyncio
    async def test_get_current_version(self, temp_db):
        """Test getting current database version."""
        version = await temp_db.migration_manager.get_current_version()
        assert isinstance(version, int)
        assert version >= 0


class TestDatabaseOperations:
    """Test database CRUD operations with models."""
    
    @pytest.mark.asyncio
    async def test_user_operations(self, temp_db):
        """Test user CRUD operations."""
        async with temp_db.get_connection_context() as db:
            # Create user
            user_data = {
                'id': 'user_123',
                'email': 'test@example.com',
                'tenant_id': 'tenant_abc'
            }
            
            await db.execute(
                "INSERT INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                (user_data['id'], user_data['email'], user_data['tenant_id'])
            )
            await db.commit()
            
            # Read user
            cursor = await db.execute(
                "SELECT id, email, tenant_id FROM users WHERE id = ?",
                (user_data['id'],)
            )
            result = await cursor.fetchone()
            
            assert result is not None
            assert result[0] == user_data['id']
            assert result[1] == user_data['email']
            assert result[2] == user_data['tenant_id']
            
            # Update user
            new_email = 'updated@example.com'
            await db.execute(
                "UPDATE users SET email = ? WHERE id = ?",
                (new_email, user_data['id'])
            )
            await db.commit()
            
            cursor = await db.execute(
                "SELECT email FROM users WHERE id = ?",
                (user_data['id'],)
            )
            result = await cursor.fetchone()
            assert result[0] == new_email
            
            # Delete user
            await db.execute("DELETE FROM users WHERE id = ?", (user_data['id'],))
            await db.commit()
            
            cursor = await db.execute(
                "SELECT COUNT(*) FROM users WHERE id = ?",
                (user_data['id'],)
            )
            result = await cursor.fetchone()
            assert result[0] == 0
    
    @pytest.mark.asyncio
    async def test_session_operations(self, temp_db):
        """Test session CRUD operations."""
        async with temp_db.get_connection_context() as db:
            # First create a user (foreign key constraint)
            await db.execute(
                "INSERT INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                ('user_123', 'test@example.com', 'tenant_abc')
            )
            
            # Create session
            expires_at = datetime.utcnow() + timedelta(hours=24)
            session_data = {
                'id': 'session_xyz',
                'user_id': 'user_123',
                'tenant_id': 'tenant_abc',
                'ip': '192.168.1.1',
                'user_agent': 'Mozilla/5.0',
                'expires_at': expires_at.isoformat()
            }
            
            await db.execute(
                """INSERT INTO sessions 
                   (id, user_id, tenant_id, ip, user_agent, expires_at) 
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (session_data['id'], session_data['user_id'], session_data['tenant_id'],
                 session_data['ip'], session_data['user_agent'], session_data['expires_at'])
            )
            await db.commit()
            
            # Read session
            cursor = await db.execute(
                "SELECT id, user_id, tenant_id, ip FROM sessions WHERE id = ?",
                (session_data['id'],)
            )
            result = await cursor.fetchone()
            
            assert result is not None
            assert result[0] == session_data['id']
            assert result[1] == session_data['user_id']
            assert result[2] == session_data['tenant_id']
            assert result[3] == session_data['ip']
    
    @pytest.mark.asyncio
    async def test_conversation_operations(self, temp_db):
        """Test conversation CRUD operations."""
        async with temp_db.get_connection_context() as db:
            # First create a user (foreign key constraint)
            await db.execute(
                "INSERT INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                ('user_123', 'test@example.com', 'tenant_abc')
            )
            
            # Create conversation
            conversation_data = {
                'id': 'conv_456',
                'user_id': 'user_123',
                'tenant_id': 'tenant_abc',
                'thread_id': 'thread_789',
                'title': 'Test Conversation'
            }
            
            await db.execute(
                """INSERT INTO conversations 
                   (id, user_id, tenant_id, thread_id, title) 
                   VALUES (?, ?, ?, ?, ?)""",
                (conversation_data['id'], conversation_data['user_id'], 
                 conversation_data['tenant_id'], conversation_data['thread_id'],
                 conversation_data['title'])
            )
            await db.commit()
            
            # Read conversation
            cursor = await db.execute(
                "SELECT id, user_id, tenant_id, thread_id, title FROM conversations WHERE id = ?",
                (conversation_data['id'],)
            )
            result = await cursor.fetchone()
            
            assert result is not None
            assert result[0] == conversation_data['id']
            assert result[1] == conversation_data['user_id']
            assert result[2] == conversation_data['tenant_id']
            assert result[3] == conversation_data['thread_id']
            assert result[4] == conversation_data['title']
    
    @pytest.mark.asyncio
    async def test_foreign_key_constraints(self, temp_db):
        """Test that foreign key constraints are enforced."""
        async with temp_db.get_connection_context() as db:
            # Try to create session without user (should fail)
            with pytest.raises(Exception):  # aiosqlite.IntegrityError
                await db.execute(
                    """INSERT INTO sessions 
                       (id, user_id, tenant_id, expires_at) 
                       VALUES (?, ?, ?, ?)""",
                    ('session_xyz', 'nonexistent_user', 'tenant_abc', 
                     datetime.utcnow().isoformat())
                )
                await db.commit()
    
    @pytest.mark.asyncio
    async def test_tenant_isolation_queries(self, temp_db):
        """Test queries that ensure tenant isolation."""
        async with temp_db.get_connection_context() as db:
            # Create users for different tenants
            await db.execute(
                "INSERT INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                ('user_1', 'user1@example.com', 'tenant_a')
            )
            await db.execute(
                "INSERT INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                ('user_2', 'user2@example.com', 'tenant_b')
            )
            
            # Create conversations for each user
            await db.execute(
                """INSERT INTO conversations 
                   (id, user_id, tenant_id, thread_id, title) 
                   VALUES (?, ?, ?, ?, ?)""",
                ('conv_1', 'user_1', 'tenant_a', 'thread_1', 'Tenant A Conversation')
            )
            await db.execute(
                """INSERT INTO conversations 
                   (id, user_id, tenant_id, thread_id, title) 
                   VALUES (?, ?, ?, ?, ?)""",
                ('conv_2', 'user_2', 'tenant_b', 'thread_2', 'Tenant B Conversation')
            )
            await db.commit()
            
            # Query conversations for tenant A only
            cursor = await db.execute(
                "SELECT id, title FROM conversations WHERE tenant_id = ?",
                ('tenant_a',)
            )
            tenant_a_conversations = await cursor.fetchall()
            
            assert len(tenant_a_conversations) == 1
            assert tenant_a_conversations[0][0] == 'conv_1'
            assert tenant_a_conversations[0][1] == 'Tenant A Conversation'
            
            # Query conversations for tenant B only
            cursor = await db.execute(
                "SELECT id, title FROM conversations WHERE tenant_id = ?",
                ('tenant_b',)
            )
            tenant_b_conversations = await cursor.fetchall()
            
            assert len(tenant_b_conversations) == 1
            assert tenant_b_conversations[0][0] == 'conv_2'
            assert tenant_b_conversations[0][1] == 'Tenant B Conversation'