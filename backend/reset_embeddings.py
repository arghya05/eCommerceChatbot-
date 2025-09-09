#!/usr/bin/env python3
"""
Complete script to reset all embeddings - cache and indexes.
"""

import asyncio
import sys
import os
import glob

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.cache_service import cache_service, CacheType


async def reset_all_embeddings():
    """Reset all embedding-related data."""
    print("🔄 Starting complete embedding reset...")
    
    success = True
    
    # 1. Clear embedding cache
    try:
        cache_service.start_cleanup_task()
        
        cache_count = await cache_service.invalidate_type(CacheType.EMBEDDING)
        print(f"✅ Cleared {cache_count} embedding cache entries")
        
    except Exception as e:
        print(f"❌ Error clearing embedding cache: {e}")
        success = False
    finally:
        await cache_service.stop_cleanup_task()
    
    # 2. Clear FAISS indexes
    try:
        faiss_dir = "faiss"
        if os.path.exists(faiss_dir):
            index_files = glob.glob(os.path.join(faiss_dir, "*.index"))
            metadata_files = glob.glob(os.path.join(faiss_dir, "*.metadata.json"))
            
            total_files = len(index_files) + len(metadata_files)
            
            for file_path in index_files + metadata_files:
                os.remove(file_path)
                print(f"🗑️  Removed: {os.path.basename(file_path)}")
            
            if total_files > 0:
                print(f"✅ Cleared {total_files} FAISS files")
            else:
                print("📁 No FAISS files found")
        else:
            print("📁 FAISS directory doesn't exist")
            
    except Exception as e:
        print(f"❌ Error clearing FAISS indexes: {e}")
        success = False
    
    # 3. Show final status
    if success:
        print("\n🎉 Embedding reset completed successfully!")
        print("💡 Next steps:")
        print("   - Restart your application")
        print("   - New embeddings will be generated on first use")
    else:
        print("\n⚠️  Embedding reset completed with some errors")
    
    return success


if __name__ == "__main__":
    asyncio.run(reset_all_embeddings())