#!/usr/bin/env python3
"""
Script to clear embedding cache from the system.
"""

import asyncio
import sys
import os

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.cache_service import cache_service, CacheType


async def clear_embedding_cache():
    """Clear all embedding cache entries."""
    try:
        # Start the cache service
        cache_service.start_cleanup_task()
        
        # Clear all embedding cache entries
        count = await cache_service.invalidate_type(CacheType.EMBEDDING)
        
        print(f"✅ Cleared {count} embedding cache entries")
        
        # Show cache stats after clearing
        stats = await cache_service.get_stats()
        print(f"📊 Cache stats after clearing:")
        print(f"   - Total entries: {stats['total_entries']}")
        print(f"   - Memory usage: {stats['total_size_mb']} MB")
        print(f"   - Entries by type: {stats['entries_by_type']}")
        
    except Exception as e:
        print(f"❌ Error clearing embedding cache: {e}")
        return False
    finally:
        # Stop cleanup task
        await cache_service.stop_cleanup_task()
    
    return True


async def clear_tenant_embedding_cache(tenant_id: str):
    """Clear embedding cache for a specific tenant."""
    try:
        cache_service.start_cleanup_task()
        
        count = await cache_service.invalidate_type(CacheType.EMBEDDING, tenant_id)
        
        print(f"✅ Cleared {count} embedding cache entries for tenant '{tenant_id}'")
        
    except Exception as e:
        print(f"❌ Error clearing embedding cache for tenant '{tenant_id}': {e}")
        return False
    finally:
        await cache_service.stop_cleanup_task()
    
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1:
        tenant_id = sys.argv[1]
        print(f"🧹 Clearing embedding cache for tenant: {tenant_id}")
        asyncio.run(clear_tenant_embedding_cache(tenant_id))
    else:
        print("🧹 Clearing all embedding cache...")
        asyncio.run(clear_embedding_cache())