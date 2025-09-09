"""
Caching service with tenant isolation and TTL-based expiration.

This service provides a caching layer for responses, embeddings, and other data
with strict tenant isolation using prefixed cache keys and TTL-based expiration.
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union, Tuple
from dataclasses import dataclass
from enum import Enum
import hashlib

logger = logging.getLogger(__name__)


class CacheType(Enum):
    """Types of cached data for different TTL policies."""
    RESPONSE = "response"
    EMBEDDING = "embedding"
    SEARCH_RESULT = "search_result"
    PRODUCT_DATA = "product_data"
    SESSION_DATA = "session_data"


@dataclass
class CacheEntry:
    """Represents a cached entry with metadata."""
    key: str
    value: Any
    created_at: float
    expires_at: float
    cache_type: CacheType
    tenant_id: str
    user_id: Optional[str] = None
    size_bytes: int = 0


class CacheServiceError(Exception):
    """Base exception for cache service errors."""
    pass


class CacheService:
    """
    Tenant-isolated caching service with TTL-based expiration.
    
    All cache keys are prefixed with {tenant_id}:{user_id} or {tenant_id} to ensure
    complete tenant isolation. Different cache types have different TTL policies.
    """
    
    def __init__(self, 
                 max_memory_mb: int = 100,
                 cleanup_interval_seconds: int = 300):  # 5 minutes
        """
        Initialize cache service.
        
        Args:
            max_memory_mb: Maximum memory usage in MB
            cleanup_interval_seconds: How often to run cleanup
        """
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.cleanup_interval = cleanup_interval_seconds
        
        # In-memory cache storage
        self._cache: Dict[str, CacheEntry] = {}
        self._cache_lock = asyncio.Lock()
        
        # TTL policies for different cache types (in seconds)
        self._ttl_policies = {
            CacheType.RESPONSE: 300,        # 5 minutes
            CacheType.EMBEDDING: 3600,      # 1 hour
            CacheType.SEARCH_RESULT: 600,   # 10 minutes
            CacheType.PRODUCT_DATA: 1800,   # 30 minutes
            CacheType.SESSION_DATA: 900,    # 15 minutes
        }
        
        # Cleanup task
        self._cleanup_task: Optional[asyncio.Task] = None
        self._shutdown_event = asyncio.Event()
        
        # Statistics
        self._stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
            "expired_cleanups": 0,
            "memory_cleanups": 0,
            "total_size_bytes": 0
        }
        
        logger.info(f"Cache service initialized with {max_memory_mb}MB limit")
    
    def start_cleanup_task(self) -> None:
        """Start the background cleanup task."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Cache cleanup task started")
    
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
            logger.info("Cache cleanup task stopped")
    
    async def _cleanup_loop(self) -> None:
        """Background task to cleanup expired entries and manage memory."""
        while not self._shutdown_event.is_set():
            try:
                expired_count = await self._cleanup_expired()
                if expired_count > 0:
                    logger.debug(f"Cleaned up {expired_count} expired cache entries")
                
                memory_count = await self._cleanup_memory()
                if memory_count > 0:
                    logger.debug(f"Evicted {memory_count} cache entries for memory management")
                
                # Wait for cleanup interval or shutdown event
                try:
                    await asyncio.wait_for(
                        self._shutdown_event.wait(), 
                        timeout=self.cleanup_interval
                    )
                    break  # Shutdown requested
                except asyncio.TimeoutError:
                    continue  # Continue cleanup loop
                    
            except Exception as e:
                logger.error(f"Error in cache cleanup loop: {e}", exc_info=True)
                # Wait a bit before retrying to avoid tight error loops
                try:
                    await asyncio.wait_for(self._shutdown_event.wait(), timeout=60)
                    break
                except asyncio.TimeoutError:
                    continue
    
    def _generate_cache_key(self, 
                          tenant_id: str, 
                          user_id: Optional[str], 
                          key: str,
                          cache_type: CacheType) -> str:
        """
        Generate a tenant-isolated cache key.
        
        Args:
            tenant_id: Tenant identifier
            user_id: User identifier (optional for tenant-wide caching)
            key: Base cache key
            cache_type: Type of cached data
            
        Returns:
            Prefixed cache key ensuring tenant isolation
        """
        # Hash the key to ensure consistent length and avoid special characters
        key_hash = hashlib.md5(key.encode()).hexdigest()
        
        if user_id:
            # User-specific cache key: {tenant_id}:{user_id}:{type}:{key_hash}
            return f"{tenant_id}:{user_id}:{cache_type.value}:{key_hash}"
        else:
            # Tenant-wide cache key: {tenant_id}:{type}:{key_hash}
            return f"{tenant_id}:{cache_type.value}:{key_hash}"
    
    def _calculate_size(self, value: Any) -> int:
        """Calculate approximate size of cached value in bytes."""
        try:
            if isinstance(value, (str, bytes)):
                return len(value.encode() if isinstance(value, str) else value)
            elif isinstance(value, (int, float)):
                return 8
            elif isinstance(value, (list, dict)):
                return len(json.dumps(value, default=str).encode())
            else:
                return len(str(value).encode())
        except Exception:
            return 100  # Default estimate
    
    async def set(self, 
                  tenant_id: str,
                  key: str,
                  value: Any,
                  cache_type: CacheType,
                  user_id: Optional[str] = None,
                  ttl_seconds: Optional[int] = None) -> bool:
        """
        Set a value in the cache with tenant isolation.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            value: Value to cache
            cache_type: Type of cached data
            user_id: User identifier (optional)
            ttl_seconds: Custom TTL in seconds (optional)
            
        Returns:
            True if cached successfully, False otherwise
        """
        try:
            cache_key = self._generate_cache_key(tenant_id, user_id, key, cache_type)
            
            # Calculate TTL
            ttl = ttl_seconds if ttl_seconds is not None else self._ttl_policies[cache_type]
            now = time.time()
            expires_at = now + ttl
            
            # Calculate size
            size_bytes = self._calculate_size(value)
            
            async with self._cache_lock:
                # Remove existing entry if present
                if cache_key in self._cache:
                    old_entry = self._cache[cache_key]
                    self._stats["total_size_bytes"] -= old_entry.size_bytes
                
                # Create new entry
                entry = CacheEntry(
                    key=cache_key,
                    value=value,
                    created_at=now,
                    expires_at=expires_at,
                    cache_type=cache_type,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    size_bytes=size_bytes
                )
                
                self._cache[cache_key] = entry
                self._stats["total_size_bytes"] += size_bytes
                
                logger.debug(f"Cached {cache_type.value} for tenant {tenant_id}, "
                           f"user {user_id}, size: {size_bytes} bytes, TTL: {ttl}s")
                
                return True
                
        except Exception as e:
            logger.error(f"Failed to cache {cache_type.value} for tenant {tenant_id}: {e}")
            return False
    
    async def get(self, 
                  tenant_id: str,
                  key: str,
                  cache_type: CacheType,
                  user_id: Optional[str] = None) -> Optional[Any]:
        """
        Get a value from the cache with tenant isolation.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            cache_type: Type of cached data
            user_id: User identifier (optional)
            
        Returns:
            Cached value if found and not expired, None otherwise
        """
        try:
            cache_key = self._generate_cache_key(tenant_id, user_id, key, cache_type)
            now = time.time()
            
            async with self._cache_lock:
                entry = self._cache.get(cache_key)
                
                if not entry:
                    self._stats["misses"] += 1
                    return None
                
                # Check expiration
                if now >= entry.expires_at:
                    logger.debug(f"Cache entry expired for {cache_type.value}, tenant {tenant_id}")
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    self._stats["misses"] += 1
                    return None
                
                self._stats["hits"] += 1
                logger.debug(f"Cache hit for {cache_type.value}, tenant {tenant_id}, user {user_id}")
                return entry.value
                
        except Exception as e:
            logger.error(f"Failed to get {cache_type.value} from cache for tenant {tenant_id}: {e}")
            self._stats["misses"] += 1
            return None
    
    async def delete(self, 
                     tenant_id: str,
                     key: str,
                     cache_type: CacheType,
                     user_id: Optional[str] = None) -> bool:
        """
        Delete a specific cache entry.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            cache_type: Type of cached data
            user_id: User identifier (optional)
            
        Returns:
            True if deleted, False if not found
        """
        try:
            cache_key = self._generate_cache_key(tenant_id, user_id, key, cache_type)
            
            async with self._cache_lock:
                entry = self._cache.get(cache_key)
                if entry:
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    logger.debug(f"Deleted cache entry for {cache_type.value}, tenant {tenant_id}")
                    return True
                return False
                
        except Exception as e:
            logger.error(f"Failed to delete {cache_type.value} from cache for tenant {tenant_id}: {e}")
            return False
    
    async def invalidate_tenant(self, tenant_id: str) -> int:
        """
        Invalidate all cache entries for a specific tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Number of entries invalidated
        """
        try:
            count = 0
            keys_to_delete = []
            
            async with self._cache_lock:
                for cache_key, entry in self._cache.items():
                    if entry.tenant_id == tenant_id:
                        keys_to_delete.append(cache_key)
                
                for cache_key in keys_to_delete:
                    entry = self._cache[cache_key]
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    count += 1
                
                if count > 0:
                    logger.info(f"Invalidated {count} cache entries for tenant {tenant_id}")
                
                return count
                
        except Exception as e:
            logger.error(f"Failed to invalidate cache for tenant {tenant_id}: {e}")
            return 0
    
    async def invalidate_user(self, tenant_id: str, user_id: str) -> int:
        """
        Invalidate all cache entries for a specific user.
        
        Args:
            tenant_id: Tenant identifier
            user_id: User identifier
            
        Returns:
            Number of entries invalidated
        """
        try:
            count = 0
            keys_to_delete = []
            
            async with self._cache_lock:
                for cache_key, entry in self._cache.items():
                    if entry.tenant_id == tenant_id and entry.user_id == user_id:
                        keys_to_delete.append(cache_key)
                
                for cache_key in keys_to_delete:
                    entry = self._cache[cache_key]
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    count += 1
                
                if count > 0:
                    logger.info(f"Invalidated {count} cache entries for user {user_id} in tenant {tenant_id}")
                
                return count
                
        except Exception as e:
            logger.error(f"Failed to invalidate cache for user {user_id} in tenant {tenant_id}: {e}")
            return 0
    
    async def invalidate_type(self, cache_type: CacheType, tenant_id: Optional[str] = None) -> int:
        """
        Invalidate all cache entries of a specific type.
        
        Args:
            cache_type: Type of cached data to invalidate
            tenant_id: Optional tenant filter
            
        Returns:
            Number of entries invalidated
        """
        try:
            count = 0
            keys_to_delete = []
            
            async with self._cache_lock:
                for cache_key, entry in self._cache.items():
                    if entry.cache_type == cache_type:
                        if tenant_id is None or entry.tenant_id == tenant_id:
                            keys_to_delete.append(cache_key)
                
                for cache_key in keys_to_delete:
                    entry = self._cache[cache_key]
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    count += 1
                
                if count > 0:
                    tenant_msg = f" for tenant {tenant_id}" if tenant_id else ""
                    logger.info(f"Invalidated {count} {cache_type.value} cache entries{tenant_msg}")
                
                return count
                
        except Exception as e:
            logger.error(f"Failed to invalidate {cache_type.value} cache entries: {e}")
            return 0
    
    async def _cleanup_expired(self) -> int:
        """Clean up expired cache entries."""
        try:
            now = time.time()
            count = 0
            keys_to_delete = []
            
            async with self._cache_lock:
                for cache_key, entry in self._cache.items():
                    if now >= entry.expires_at:
                        keys_to_delete.append(cache_key)
                
                for cache_key in keys_to_delete:
                    entry = self._cache[cache_key]
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    count += 1
                
                self._stats["expired_cleanups"] += count
                return count
                
        except Exception as e:
            logger.error(f"Error during expired cache cleanup: {e}")
            return 0
    
    async def _cleanup_memory(self) -> int:
        """Clean up cache entries to manage memory usage."""
        try:
            if self._stats["total_size_bytes"] <= self.max_memory_bytes:
                return 0
            
            count = 0
            target_size = int(self.max_memory_bytes * 0.8)  # Clean to 80% of limit
            
            async with self._cache_lock:
                # Sort entries by creation time (oldest first)
                entries = list(self._cache.items())
                entries.sort(key=lambda x: x[1].created_at)
                
                for cache_key, entry in entries:
                    if self._stats["total_size_bytes"] <= target_size:
                        break
                    
                    del self._cache[cache_key]
                    self._stats["total_size_bytes"] -= entry.size_bytes
                    count += 1
                
                self._stats["memory_cleanups"] += count
                self._stats["evictions"] += count
                
                return count
                
        except Exception as e:
            logger.error(f"Error during memory cache cleanup: {e}")
            return 0
    
    async def clear_all(self) -> int:
        """
        Clear all cache entries.
        
        Returns:
            Number of entries cleared
        """
        try:
            async with self._cache_lock:
                count = len(self._cache)
                self._cache.clear()
                self._stats["total_size_bytes"] = 0
                
                logger.info(f"Cleared all {count} cache entries")
                return count
                
        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")
            return 0
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache statistics
        """
        async with self._cache_lock:
            total_entries = len(self._cache)
            hit_rate = (self._stats["hits"] / (self._stats["hits"] + self._stats["misses"])) * 100 if (self._stats["hits"] + self._stats["misses"]) > 0 else 0
            
            # Count entries by type
            type_counts = {}
            tenant_counts = {}
            
            for entry in self._cache.values():
                type_counts[entry.cache_type.value] = type_counts.get(entry.cache_type.value, 0) + 1
                tenant_counts[entry.tenant_id] = tenant_counts.get(entry.tenant_id, 0) + 1
            
            return {
                "total_entries": total_entries,
                "total_size_bytes": self._stats["total_size_bytes"],
                "total_size_mb": round(self._stats["total_size_bytes"] / (1024 * 1024), 2),
                "max_size_mb": round(self.max_memory_bytes / (1024 * 1024), 2),
                "memory_usage_percent": round((self._stats["total_size_bytes"] / self.max_memory_bytes) * 100, 2),
                "hit_rate_percent": round(hit_rate, 2),
                "hits": self._stats["hits"],
                "misses": self._stats["misses"],
                "evictions": self._stats["evictions"],
                "expired_cleanups": self._stats["expired_cleanups"],
                "memory_cleanups": self._stats["memory_cleanups"],
                "entries_by_type": type_counts,
                "entries_by_tenant": tenant_counts,
                "ttl_policies": {k.value: v for k, v in self._ttl_policies.items()}
            }
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the cache service.
        
        Returns:
            Health status information
        """
        try:
            stats = await self.get_stats()
            
            # Check if memory usage is too high
            memory_usage = stats["memory_usage_percent"]
            status = "healthy"
            
            if memory_usage > 90:
                status = "warning"
            elif memory_usage > 95:
                status = "unhealthy"
            
            return {
                "status": status,
                "memory_usage_percent": memory_usage,
                "total_entries": stats["total_entries"],
                "hit_rate_percent": stats["hit_rate_percent"],
                "cleanup_task_running": self._cleanup_task is not None and not self._cleanup_task.done(),
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": time.time()
            }


# Global cache service instance
cache_service = CacheService()