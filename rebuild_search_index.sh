#!/bin/bash

# Rebuild Search Index with Enhanced Accuracy
# This script rebuilds the FAISS index with improved embeddings for better search accuracy

echo "🔧 Rebuilding Search Index for Better Accuracy"
echo "=============================================="

# Clear existing embeddings first
echo "🧹 Clearing existing embeddings..."
./reset.sh

echo ""
echo "🔄 Rebuilding with enhanced embeddings..."
cd backend && python rebuild_enhanced_index.py

echo ""
echo "🎉 Search index rebuild complete!"
echo "💡 Your search accuracy should now be significantly improved."
echo "   - Category-specific searches (shoes, clothing, etc.) will be more accurate"
echo "   - Better filtering of irrelevant results"
echo "   - Enhanced product categorization"