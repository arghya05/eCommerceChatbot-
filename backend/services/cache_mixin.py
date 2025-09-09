"""
Cache integration mixin for services to easily add caching capabilities.

This mixin provides common caching patterns for services that need to cache
responses, embeddings, or other data with tenant isolation.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Union, Callable, Awaitable
from functools import wraps
import hashlib

from .cache_service import CacheService, CacheType

logger = logging.getLogger(__name__)


class CacheMixin:
    """
    Mixin class to add caching capabilities to services.
    
    Services that inherit from this mixin can easily cache method results
    with tenant isolation and TTL-based expiration.
    """
    
    def __init__(self, cache_service: CacheService, *args, **kwargs):
        """
        Initialize cache mixin.
        
        Args:
            cache_service: Cache service instance
        """
        super().__init__(*args, **kwargs)
        self.cache_service = cache_service
    
    def _generate_method_cache_key(self, 
                                  method_name: str, 
                                  args: tuple, 
                                  kwargs: dict) -> str:
        """
        Generate a cache key for a method call.
        
        Args:
            method_name: Name of the method
            args: Method arguments
            kwargs: Method keyword arguments
            
        Returns:
            Cache key string
        """
        # Create a deterministic key from method name and arguments
        key_data = {
            "method": method_name,
            "args": args,
            "kwargs": kwargs
        }
        
        # Convert to JSON and hash for consistent key
        key_json = json.dumps(key_data, sort_keys=True, default=str)
        key_hash = hashlib.sha256(key_json.encode()).hexdigest()
        
        return f"{method_name}:{key_hash}"
    
    async def cache_get(self, 
                       tenant_id: str,
                       key: str,
                       cache_type: CacheType,
                       user_id: Optional[str] = None) -> Optional[Any]:
        """
        Get a value from cache with tenant isolation.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            cache_type: Type of cached data
            user_id: User identifier (optional)
            
        Returns:
            Cached value if found, None otherwise
        """
        return await self.cache_service.get(tenant_id, key, cache_type, user_id)
    
    async def cache_set(self, 
                       tenant_id: str,
                       key: str,
                       value: Any,
                       cache_type: CacheType,
                       user_id: Optional[str] = None,
                       ttl_seconds: Optional[int] = None) -> bool:
        """
        Set a value in cache with tenant isolation.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            value: Value to cache
            cache_type: Type of cached data
            user_id: User identifier (optional)
            ttl_seconds: Custom TTL in seconds (optional)
            
        Returns:
            True if cached successfully
        """
        return await self.cache_service.set(
            tenant_id, key, value, cache_type, user_id, ttl_seconds
        )
    
    async def cache_delete(self, 
                          tenant_id: str,
                          key: str,
                          cache_type: CacheType,
                          user_id: Optional[str] = None) -> bool:
        """
        Delete a value from cache.
        
        Args:
            tenant_id: Tenant identifier
            key: Cache key
            cache_type: Type of cached data
            user_id: User identifier (optional)
            
        Returns:
            True if deleted
        """
        return await self.cache_service.delete(tenant_id, key, cache_type, user_id)
    
    async def cache_invalidate_tenant(self, tenant_id: str) -> int:
        """
        Invalidate all cache entries for a tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Number of entries invalidated
        """
        return await self.cache_service.invalidate_tenant(tenant_id)
    
    async def cache_invalidate_user(self, tenant_id: str, user_id: str) -> int:
        """
        Invalidate all cache entries for a user.
        
        Args:
            tenant_id: Tenant identifier
            user_id: User identifier
            
        Returns:
            Number of entries invalidated
        """
        return await self.cache_service.invalidate_user(tenant_id, user_id)
    
    async def cache_invalidate_type(self, 
                                   cache_type: CacheType, 
                                   tenant_id: Optional[str] = None) -> int:
        """
        Invalidate all cache entries of a specific type.
        
        Args:
            cache_type: Type of cached data
            tenant_id: Optional tenant filter
            
        Returns:
            Number of entries invalidated
        """
        return await self.cache_service.invalidate_type(cache_type, tenant_id)


def cached_method(cache_type: CacheType, 
                 ttl_seconds: Optional[int] = None,
                 user_specific: bool = True):
    """
    Decorator to cache method results with tenant isolation.
    
    Args:
        cache_type: Type of cached data
        ttl_seconds: Custom TTL in seconds (optional)
        user_specific: Whether cache should be user-specific
        
    Returns:
        Decorated method with caching
    """
    def decorator(func: Callable[..., Awaitable[Any]]):
        @wraps(func)
        async def wrapper(self, *args, **kwargs):
            # Check if the service has cache capabilities
            if not hasattr(self, 'cache_service'):
                logger.warning(f"Method {func.__name__} decorated with @cached_method but service has no cache_service")
                return await func(self, *args, **kwargs)
            
            # Extract tenant_id and user_id from arguments
            tenant_id = None
            user_id = None
            
            # Look for tenant_id in kwargs first, then args
            if 'tenant_id' in kwargs:
                tenant_id = kwargs['tenant_id']
            elif len(args) > 1:  # args[0] is self, args[1] might be tenant_id
                tenant_id = args[1]
            elif len(args) > 0 and hasattr(args[0], 'tenant_id'):
                tenant_id = args[0].tenant_id
            
            # Look for user_id in kwargs first, then args
            if user_specific:
                if 'user_id' in kwargs:
                    user_id = kwargs['user_id']
                elif len(args) > 2:  # args[0] is self, args[1] is tenant_id, args[2] might be user_id
                    user_id = args[2]
                elif len(args) > 0 and hasattr(args[0], 'user_id'):
                    user_id = args[0].user_id
            
            if not tenant_id:
                logger.warning(f"No tenant_id found for cached method {func.__name__}, skipping cache")
                return await func(self, *args, **kwargs)
            
            # Generate cache key
            cache_key = self._generate_method_cache_key(func.__name__, args, kwargs)
            
            # Try to get from cache
            cached_result = await self.cache_get(tenant_id, cache_key, cache_type, user_id)
            if cached_result is not None:
                logger.debug(f"Cache hit for {func.__name__} in tenant {tenant_id}")
                return cached_result
            
            # Execute method and cache result
            result = await func(self, *args, **kwargs)
            
            # Cache the result
            await self.cache_set(tenant_id, cache_key, result, cache_type, user_id, ttl_seconds)
            logger.debug(f"Cached result for {func.__name__} in tenant {tenant_id}")
            
            return result
        
        return wrapper
    return decorator


def cache_invalidate_on_update(cache_types: List[CacheType], 
                              tenant_specific: bool = True,
                              user_specific: bool = False):
    """
    Decorator to invalidate cache entries when a method is called.
    
    This is useful for methods that update data and should invalidate
    related cache entries.
    
    Args:
        cache_types: List of cache types to invalidate
        tenant_specific: Whether to invalidate tenant-specific entries
        user_specific: Whether to invalidate user-specific entries
        
    Returns:
        Decorated method with cache invalidation
    """
    def decorator(func: Callable[..., Awaitable[Any]]):
        @wraps(func)
        async def wrapper(self, *args, **kwargs):
            # Execute the method first
            result = await func(self, *args, **kwargs)
            
            # Check if the service has cache capabilities
            if not hasattr(self, 'cache_service'):
                return result
            
            # Extract tenant_id and user_id from arguments
            tenant_id = None
            user_id = None
            
            if 'tenant_id' in kwargs:
                tenant_id = kwargs['tenant_id']
            elif len(args) > 1:  # args[0] is self, args[1] might be tenant_id
                tenant_id = args[1]
            elif len(args) > 0 and hasattr(args[0], 'tenant_id'):
                tenant_id = args[0].tenant_id
            
            if user_specific:
                if 'user_id' in kwargs:
                    user_id = kwargs['user_id']
                elif len(args) > 2:  # args[0] is self, args[1] is tenant_id, args[2] might be user_id
                    user_id = args[2]
                elif len(args) > 0 and hasattr(args[0], 'user_id'):
                    user_id = args[0].user_id
            
            # Invalidate cache entries
            for cache_type in cache_types:
                if user_specific and user_id and tenant_id:
                    await self.cache_invalidate_user(tenant_id, user_id)
                elif tenant_specific and tenant_id:
                    await self.cache_invalidate_type(cache_type, tenant_id)
                else:
                    await self.cache_invalidate_type(cache_type)
            
            logger.debug(f"Invalidated cache for {func.__name__} in tenant {tenant_id}")
            
            return result
        
        return wrapper
    return decorator