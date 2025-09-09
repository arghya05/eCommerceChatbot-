"""
Session management service for handling user authentication and session lifecycle.
"""
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import logging
import asyncio
from contextlib import asynccontextmanager

from database import get_db_context
from models.auth import AuthContext, Session, User

logger = logging.getLogger(__name__)


class SessionManager:
    """Manages user sessions with secure cookie handling and OWASP compliance."""
    
    def __init__(self, 
                 session_timeout_hours: int = 24,
                 idle_timeout_hours: int = 2,
                 cleanup_interval_minutes: int = 30):
        """
        Initialize SessionManager with configurable timeouts.
        
        Args:
            session_timeout_hours: Absolute session timeout in hours
            idle_timeout_hours: Idle timeout in hours
            cleanup_interval_minutes: How often to run cleanup in minutes
        """
        self.session_timeout = timedelta(hours=session_timeout_hours)
        self.idle_timeout = timedelta(hours=idle_timeout_hours)
        self.cleanup_interval = timedelta(minutes=cleanup_interval_minutes)
        self._cleanup_task: Optional[asyncio.Task] = None
        self._shutdown_event = asyncio.Event()
    
    def start_cleanup_task(self) -> None:
        """Start the background cleanup task."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Session cleanup task started")
    
    async def stop_cleanup_task(self) -> None:
        """Stop the background cleanup task."""
        self._shutdown_event.set()
        if self._cleanup_task and not self._cleanup_task.done():
            try:
                await asyncio.wait_for(self._cleanup_task, timeout=5.0)
            except asyncio.TimeoutError:
                self._cleanup_task.cancel()
                try:
                    await self._cleanup_task
                except asyncio.CancelledError:
                    pass
            logger.info("Session cleanup task stopped")
    
    async def _cleanup_loop(self) -> None:
        """Background task to cleanup expired sessions."""
        while not self._shutdown_event.is_set():
            try:
                cleaned_count = await self.cleanup_expired_sessions()
                if cleaned_count > 0:
                    logger.info(f"Cleaned up {cleaned_count} expired sessions")
                
                # Wait for cleanup interval or shutdown event
                try:
                    await asyncio.wait_for(
                        self._shutdown_event.wait(), 
                        timeout=self.cleanup_interval.total_seconds()
                    )
                    break  # Shutdown requested
                except asyncio.TimeoutError:
                    continue  # Continue cleanup loop
                    
            except Exception as e:
                logger.error(f"Error in session cleanup loop: {e}", exc_info=True)
                # Wait a bit before retrying to avoid tight error loops
                try:
                    await asyncio.wait_for(self._shutdown_event.wait(), timeout=60)
                    break
                except asyncio.TimeoutError:
                    continue
    
    def _generate_session_id(self) -> str:
        """Generate a cryptographically secure session ID."""
        return secrets.token_urlsafe(32)
    
    def _hash_session_id(self, session_id: str) -> str:
        """Hash session ID for secure storage."""
        return hashlib.sha256(session_id.encode()).hexdigest()
    
    async def create_session(self, 
                           user_id: str, 
                           tenant_id: str, 
                           ip: Optional[str] = None,
                           user_agent: Optional[str] = None) -> str:
        """
        Create a new session for the user.
        
        Args:
            user_id: User identifier
            tenant_id: Tenant identifier
            ip: Client IP address
            user_agent: Client user agent string
            
        Returns:
            Session ID for cookie storage
            
        Raises:
            Exception: If session creation fails
        """
        try:
            session_id = self._generate_session_id()
            session_hash = self._hash_session_id(session_id)
            now = datetime.utcnow()
            expires_at = now + self.session_timeout
            
            async with get_db_context() as db:
                await db.execute("""
                    INSERT INTO sessions (id, user_id, tenant_id, ip, user_agent, 
                                        created_at, last_seen, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (session_hash, user_id, tenant_id, ip, user_agent, 
                     now, now, expires_at))
                await db.commit()
            
            logger.info(f"Created session for user {user_id} in tenant {tenant_id}")
            return session_id
            
        except Exception as e:
            logger.error(f"Failed to create session for user {user_id}: {e}", exc_info=True)
            raise
    
    async def validate_session(self, session_id: str) -> Optional[AuthContext]:
        """
        Validate a session and return auth context if valid.
        
        Args:
            session_id: Session ID from cookie
            
        Returns:
            AuthContext if session is valid, None otherwise
        """
        if not session_id:
            return None
            
        try:
            session_hash = self._hash_session_id(session_id)
            now = datetime.utcnow()
            
            async with get_db_context() as db:
                cursor = await db.execute("""
                    SELECT user_id, tenant_id, last_seen, expires_at
                    FROM sessions 
                    WHERE id = ? AND expires_at > ?
                """, (session_hash, now))
                
                row = await cursor.fetchone()
                if not row:
                    return None
                
                user_id, tenant_id, last_seen_str, expires_at_str = row
                # Parse last_seen, handling both timezone-aware and naive formats
                if last_seen_str.endswith('Z'):
                    last_seen = datetime.fromisoformat(last_seen_str.replace('Z', '+00:00')).replace(tzinfo=None)
                else:
                    last_seen = datetime.fromisoformat(last_seen_str)
                
                # Check idle timeout
                if now - last_seen > self.idle_timeout:
                    logger.info(f"Session {session_hash[:8]}... expired due to idle timeout")
                    await self._invalidate_session_by_hash(session_hash, db)
                    return None
                
                # Update last_seen timestamp
                await db.execute("""
                    UPDATE sessions 
                    SET last_seen = ? 
                    WHERE id = ?
                """, (now, session_hash))
                await db.commit()
                
                return AuthContext(
                    user_id=user_id,
                    tenant_id=tenant_id,
                    session_id=session_id
                )
                
        except Exception as e:
            logger.error(f"Error validating session: {e}", exc_info=True)
            return None
    
    async def invalidate_session(self, session_id: str) -> bool:
        """
        Invalidate a specific session.
        
        Args:
            session_id: Session ID to invalidate
            
        Returns:
            True if session was invalidated, False if not found
        """
        if not session_id:
            return False
            
        try:
            session_hash = self._hash_session_id(session_id)
            
            async with get_db_context() as db:
                return await self._invalidate_session_by_hash(session_hash, db)
                
        except Exception as e:
            logger.error(f"Error invalidating session: {e}", exc_info=True)
            return False
    
    async def _invalidate_session_by_hash(self, session_hash: str, db) -> bool:
        """Internal method to invalidate session by hash with existing db connection."""
        cursor = await db.execute("""
            DELETE FROM sessions WHERE id = ?
        """, (session_hash,))
        await db.commit()
        
        deleted = cursor.rowcount > 0
        if deleted:
            logger.info(f"Invalidated session {session_hash[:8]}...")
        
        return deleted
    
    async def invalidate_user_sessions(self, user_id: str, tenant_id: str) -> int:
        """
        Invalidate all sessions for a specific user.
        
        Args:
            user_id: User identifier
            tenant_id: Tenant identifier
            
        Returns:
            Number of sessions invalidated
        """
        try:
            async with get_db_context() as db:
                cursor = await db.execute("""
                    DELETE FROM sessions 
                    WHERE user_id = ? AND tenant_id = ?
                """, (user_id, tenant_id))
                await db.commit()
                
                count = cursor.rowcount
                if count > 0:
                    logger.info(f"Invalidated {count} sessions for user {user_id}")
                
                return count
                
        except Exception as e:
            logger.error(f"Error invalidating user sessions: {e}", exc_info=True)
            return 0
    
    async def cleanup_expired_sessions(self) -> int:
        """
        Clean up expired sessions from the database.
        
        Returns:
            Number of sessions cleaned up
        """
        try:
            now = datetime.utcnow()
            
            async with get_db_context() as db:
                cursor = await db.execute("""
                    DELETE FROM sessions 
                    WHERE expires_at <= ? OR (last_seen <= ? AND last_seen IS NOT NULL)
                """, (now, now - self.idle_timeout))
                await db.commit()
                
                return cursor.rowcount
                
        except Exception as e:
            logger.error(f"Error cleaning up expired sessions: {e}", exc_info=True)
            return 0
    
    async def get_session_info(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get session information for debugging/monitoring.
        
        Args:
            session_id: Session ID
            
        Returns:
            Session information dict or None if not found
        """
        if not session_id:
            return None
            
        try:
            session_hash = self._hash_session_id(session_id)
            
            async with get_db_context() as db:
                cursor = await db.execute("""
                    SELECT user_id, tenant_id, ip, user_agent, 
                           created_at, last_seen, expires_at
                    FROM sessions 
                    WHERE id = ?
                """, (session_hash,))
                
                row = await cursor.fetchone()
                if not row:
                    return None
                
                user_id, tenant_id, ip, user_agent, created_at, last_seen, expires_at = row
                
                # Parse expires_at for comparison
                if expires_at.endswith('Z'):
                    expires_dt = datetime.fromisoformat(expires_at.replace('Z', '+00:00')).replace(tzinfo=None)
                else:
                    expires_dt = datetime.fromisoformat(expires_at)
                
                return {
                    "user_id": user_id,
                    "tenant_id": tenant_id,
                    "ip": ip,
                    "user_agent": user_agent,
                    "created_at": created_at,
                    "last_seen": last_seen,
                    "expires_at": expires_at,
                    "is_expired": datetime.utcnow() > expires_dt
                }
                
        except Exception as e:
            logger.error(f"Error getting session info: {e}", exc_info=True)
            return None
    
    async def get_active_session_count(self, tenant_id: Optional[str] = None) -> int:
        """
        Get count of active sessions, optionally filtered by tenant.
        
        Args:
            tenant_id: Optional tenant filter
            
        Returns:
            Number of active sessions
        """
        try:
            now = datetime.utcnow()
            
            async with get_db_context() as db:
                if tenant_id:
                    cursor = await db.execute("""
                        SELECT COUNT(*) FROM sessions 
                        WHERE tenant_id = ? AND expires_at > ? 
                        AND (last_seen > ? OR last_seen IS NULL)
                    """, (tenant_id, now, now - self.idle_timeout))
                else:
                    cursor = await db.execute("""
                        SELECT COUNT(*) FROM sessions 
                        WHERE expires_at > ? 
                        AND (last_seen > ? OR last_seen IS NULL)
                    """, (now, now - self.idle_timeout))
                
                row = await cursor.fetchone()
                return row[0] if row else 0
                
        except Exception as e:
            logger.error(f"Error getting active session count: {e}", exc_info=True)
            return 0


# Global session manager instance
session_manager = SessionManager()