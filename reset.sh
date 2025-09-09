#!/bin/bash

# Quick Reset Script - Clears everything
# Usage: ./reset.sh

echo "🔄 Quick Embedding Reset"
echo "======================="

# Navigate to backend and run the Python reset script
cd backend && python reset_embeddings.py

echo ""
echo "🎉 Reset complete! Restart your app to see changes."