"""
Database migration utilities for schema versioning and updates.
"""
import sqlite3
import aiosqlite
from pathlib import Path
from typing import List, Dict, Any
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class Migration:
    """Represents a single database migration."""
    
    def __init__(self, version: int, name: str, up_sql: str, down_sql: str = ""):
        self.version = version
        self.name = name
        self.up_sql = up_sql
        self.down_sql = down_sql


class MigrationManager:
    """Manages database migrations and versioning."""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.migrations = self._get_migrations()
    
    def _get_migrations(self) -> List[Migration]:
        """Define all database migrations in order."""
        return [
            Migration(
                version=1,
                name="initial_schema",
                up_sql="""
                -- Create migrations table
                CREATE TABLE IF NOT EXISTS migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                
                -- Users table
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    tenant_id TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                
                CREATE INDEX IF NOT EXISTS idx_users_tenant_id ON users(tenant_id);
                
                -- Sessions table  
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    ip TEXT,
                    user_agent TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                
                CREATE INDEX IF NOT EXISTS idx_sessions_user_tenant ON sessions(user_id, tenant_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);
                
                -- Conversations table
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    thread_id TEXT NOT NULL,
                    title TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                
                CREATE INDEX IF NOT EXISTS idx_conversations_user_tenant_thread ON conversations(user_id, tenant_id, thread_id);
                """,
                down_sql="""
                DROP TABLE IF EXISTS conversations;
                DROP TABLE IF EXISTS sessions;
                DROP TABLE IF EXISTS users;
                DROP TABLE IF EXISTS migrations;
                """
            ),
            Migration(
                version=2,
                name="add_user_authentication",
                up_sql="""
                -- Add authentication fields to users table
                ALTER TABLE users ADD COLUMN password_hash TEXT;
                ALTER TABLE users ADD COLUMN is_verified BOOLEAN DEFAULT FALSE;
                ALTER TABLE users ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
                
                -- Create index on email for faster lookups
                CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
                
                -- Create index on verification status
                CREATE INDEX IF NOT EXISTS idx_users_is_verified ON users(is_verified);
                
                -- Create email_verifications table
                CREATE TABLE IF NOT EXISTS email_verifications (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    verification_code TEXT NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                
                -- Create indexes for email_verifications table
                CREATE INDEX IF NOT EXISTS idx_email_verifications_user_id ON email_verifications(user_id);
                CREATE INDEX IF NOT EXISTS idx_email_verifications_code ON email_verifications(verification_code);
                CREATE INDEX IF NOT EXISTS idx_email_verifications_expires_at ON email_verifications(expires_at);
                """,
                down_sql="""
                -- Drop email_verifications table
                DROP TABLE IF EXISTS email_verifications;
                
                -- Remove authentication fields from users table
                -- Note: SQLite doesn't support DROP COLUMN, so we need to recreate the table
                CREATE TABLE users_backup AS SELECT id, email, tenant_id, created_at FROM users;
                DROP TABLE users;
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    tenant_id TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO users SELECT * FROM users_backup;
                DROP TABLE users_backup;
                
                -- Recreate original indexes
                CREATE INDEX IF NOT EXISTS idx_users_tenant_id ON users(tenant_id);
                """
            )
        ]
    
    async def get_current_version(self) -> int:
        """Get the current database schema version."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='migrations'"
                )
                table_exists = await cursor.fetchone()
                
                if not table_exists:
                    return 0
                
                cursor = await db.execute("SELECT MAX(version) FROM migrations")
                result = await cursor.fetchone()
                return result[0] if result[0] is not None else 0
        except Exception as e:
            logger.error(f"Failed to get current database version: {e}")
            return 0
    
    async def apply_migrations(self) -> None:
        """Apply all pending migrations."""
        current_version = await self.get_current_version()
        logger.info(f"Current database version: {current_version}")
        
        pending_migrations = [m for m in self.migrations if m.version > current_version]
        
        if not pending_migrations:
            logger.info("No pending migrations")
            return
        
        logger.info(f"Applying {len(pending_migrations)} migrations")
        
        async with aiosqlite.connect(self.db_path) as db:
            for migration in pending_migrations:
                try:
                    logger.info(f"Applying migration {migration.version}: {migration.name}")
                    
                    # Execute the migration SQL
                    await db.executescript(migration.up_sql)
                    
                    # Record the migration as applied
                    await db.execute(
                        "INSERT INTO migrations (version, name) VALUES (?, ?)",
                        (migration.version, migration.name)
                    )
                    
                    await db.commit()
                    logger.info(f"Successfully applied migration {migration.version}")
                    
                except Exception as e:
                    logger.error(f"Failed to apply migration {migration.version}: {e}")
                    await db.rollback()
                    raise
    
    async def rollback_migration(self, target_version: int) -> None:
        """Rollback to a specific migration version."""
        current_version = await self.get_current_version()
        
        if target_version >= current_version:
            logger.info(f"Already at or below version {target_version}")
            return
        
        migrations_to_rollback = [
            m for m in reversed(self.migrations) 
            if target_version < m.version <= current_version
        ]
        
        logger.info(f"Rolling back {len(migrations_to_rollback)} migrations")
        
        async with aiosqlite.connect(self.db_path) as db:
            for migration in migrations_to_rollback:
                try:
                    logger.info(f"Rolling back migration {migration.version}: {migration.name}")
                    
                    if migration.down_sql:
                        await db.executescript(migration.down_sql)
                    
                    # Remove migration record
                    await db.execute(
                        "DELETE FROM migrations WHERE version = ?",
                        (migration.version,)
                    )
                    
                    await db.commit()
                    logger.info(f"Successfully rolled back migration {migration.version}")
                    
                except Exception as e:
                    logger.error(f"Failed to rollback migration {migration.version}: {e}")
                    await db.rollback()
                    raise
    
    def get_migration_status(self) -> Dict[str, Any]:
        """Get current migration status information."""
        try:
            with sqlite3.connect(self.db_path) as db:
                cursor = db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='migrations'"
                )
                table_exists = cursor.fetchone()
                
                if not table_exists:
                    return {
                        "current_version": 0,
                        "latest_version": max(m.version for m in self.migrations) if self.migrations else 0,
                        "applied_migrations": [],
                        "pending_migrations": [m.name for m in self.migrations]
                    }
                
                cursor = db.execute("SELECT version, name, applied_at FROM migrations ORDER BY version")
                applied = cursor.fetchall()
                
                current_version = max(row[0] for row in applied) if applied else 0
                latest_version = max(m.version for m in self.migrations) if self.migrations else 0
                
                applied_migrations = [
                    {"version": row[0], "name": row[1], "applied_at": row[2]}
                    for row in applied
                ]
                
                pending_migrations = [
                    m.name for m in self.migrations 
                    if m.version > current_version
                ]
                
                return {
                    "current_version": current_version,
                    "latest_version": latest_version,
                    "applied_migrations": applied_migrations,
                    "pending_migrations": pending_migrations
                }
                
        except Exception as e:
            logger.error(f"Failed to get migration status: {e}")
            return {
                "current_version": 0,
                "latest_version": 0,
                "applied_migrations": [],
                "pending_migrations": [],
                "error": str(e)
            }