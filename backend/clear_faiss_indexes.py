#!/usr/bin/env python3
"""
Script to clear FAISS indexes from the filesystem.
"""

import os
import shutil
import glob


def clear_faiss_indexes(faiss_dir="faiss"):
    """Clear all FAISS index files."""
    try:
        if not os.path.exists(faiss_dir):
            print(f"📁 FAISS directory '{faiss_dir}' doesn't exist")
            return True
        
        # Find all FAISS files
        index_files = glob.glob(os.path.join(faiss_dir, "*.index"))
        metadata_files = glob.glob(os.path.join(faiss_dir, "*.metadata.json"))
        
        total_files = len(index_files) + len(metadata_files)
        
        if total_files == 0:
            print("📁 No FAISS index files found")
            return True
        
        # Remove index files
        for file_path in index_files:
            os.remove(file_path)
            print(f"🗑️  Removed index file: {file_path}")
        
        # Remove metadata files
        for file_path in metadata_files:
            os.remove(file_path)
            print(f"🗑️  Removed metadata file: {file_path}")
        
        print(f"✅ Cleared {total_files} FAISS files")
        return True
        
    except Exception as e:
        print(f"❌ Error clearing FAISS indexes: {e}")
        return False


if __name__ == "__main__":
    print("🧹 Clearing FAISS indexes...")
    clear_faiss_indexes()