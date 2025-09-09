"""
Database connection utilities and schema management for the e-commerce chatbot.
"""
import sqlite3
import aiosqlite
from pathlib import Path
from typing import Optional, AsyncContextManager
from contextlib import asynccontextmanager
import logging
from migrations import MigrationManager

logger = logging.getLogger(__name__)

# Database file path
DB_PATH = Path("data/chatbot.db")


class DatabaseManager:
    """Manages SQLite database connections and operations."""
    
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.migration_manager = MigrationManager(self.db_path)
    
    async def initialize_database(self) -> None:
        """Initialize the database with required schema using migrations."""
        try:
            logger.info(f"Initializing database at {self.db_path}")
            await self.migration_manager.apply_migrations()
            logger.info("Database initialization completed successfully")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
    
    async def get_connection(self) -> aiosqlite.Connection:
        """Get an async database connection with proper configuration."""
        conn = await aiosqlite.connect(self.db_path)
        # Enable foreign key constraints
        await conn.execute("PRAGMA foreign_keys = ON")
        # Set WAL mode for better concurrency
        await conn.execute("PRAGMA journal_mode = WAL")
        return conn
    
    def get_sync_connection(self) -> sqlite3.Connection:
        """Get a synchronous database connection with proper configuration."""
        conn = sqlite3.connect(self.db_path)
        # Enable foreign key constraints
        conn.execute("PRAGMA foreign_keys = ON")
        # Set WAL mode for better concurrency
        conn.execute("PRAGMA journal_mode = WAL")
        return conn
    
    @asynccontextmanager
    async def get_connection_context(self) -> AsyncContextManager[aiosqlite.Connection]:
        """Get a database connection as an async context manager."""
        conn = await self.get_connection()
        try:
            yield conn
        finally:
            await conn.close()
    
    async def health_check(self) -> bool:
        """Check if database is accessible and responsive."""
        try:
            async with self.get_connection_context() as db:
                await db.execute("SELECT 1")
                return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False
    
    async def get_migration_status(self) -> dict:
        """Get current migration status."""
        return self.migration_manager.get_migration_status()
    
    async def apply_migrations(self) -> None:
        """Apply pending migrations."""
        await self.migration_manager.apply_migrations()
    
    async def rollback_to_version(self, version: int) -> None:
        """Rollback database to specific version."""
        await self.migration_manager.rollback_migration(version)


# Global database manager instance
db_manager = DatabaseManager()


async def init_db() -> None:
    """Initialize the database - to be called on application startup."""
    await db_manager.initialize_database()


async def get_db() -> aiosqlite.Connection:
    """Dependency function to get database connection."""
    return await db_manager.get_connection()


@asynccontextmanager
async def get_db_context() -> AsyncContextManager[aiosqlite.Connection]:
    """Get database connection as context manager for automatic cleanup."""
    async with db_manager.get_connection_context() as conn:
        yield conn