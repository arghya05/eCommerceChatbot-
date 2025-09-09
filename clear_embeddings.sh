#!/bin/bash

# Clear Embeddings Script
# Usage: ./clear_embeddings.sh [option] [tenant_id]
# Options: cache, faiss, all, tenant

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FAISS_DIR="$SCRIPT_DIR/backend/faiss"

# Function to print colored output
print_status() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

# Function to clear embedding cache
clear_embedding_cache() {
    local tenant_id="$1"
    
    print_info "Clearing embedding cache..."
    
    if [ -n "$tenant_id" ]; then
        print_info "Targeting tenant: $tenant_id"
        cd "$BACKEND_DIR" && python clear_embedding_cache.py "$tenant_id"
    else
        cd "$BACKEND_DIR" && python clear_embedding_cache.py
    fi
    
    if [ $? -eq 0 ]; then
        print_status "Embedding cache cleared successfully"
        return 0
    else
        print_error "Failed to clear embedding cache"
        return 1
    fi
}

# Function to clear FAISS indexes
clear_faiss_indexes() {
    print_info "Clearing FAISS indexes..."
    
    if [ ! -d "$FAISS_DIR" ]; then
        print_warning "FAISS directory doesn't exist: $FAISS_DIR"
        return 0
    fi
    
    # Count files before deletion
    local index_files=$(find "$FAISS_DIR" -name "*.index" 2>/dev/null | wc -l)
    local metadata_files=$(find "$FAISS_DIR" -name "*.metadata.json" 2>/dev/null | wc -l)
    local total_files=$((index_files + metadata_files))
    
    if [ $total_files -eq 0 ]; then
        print_info "No FAISS files found to clear"
        return 0
    fi
    
    # Remove index files
    find "$FAISS_DIR" -name "*.index" -delete 2>/dev/null || true
    find "$FAISS_DIR" -name "*.metadata.json" -delete 2>/dev/null || true
    
    print_status "Cleared $total_files FAISS files"
    return 0
}

# Function to show usage
show_usage() {
    echo "Usage: $0 [OPTION] [TENANT_ID]"
    echo ""
    echo "Clear embedding cache and/or FAISS indexes"
    echo ""
    echo "Options:"
    echo "  cache              Clear only embedding cache"
    echo "  faiss              Clear only FAISS indexes"
    echo "  all                Clear both cache and indexes (default)"
    echo "  tenant TENANT_ID   Clear cache for specific tenant"
    echo "  -h, --help         Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0                 # Clear everything"
    echo "  $0 cache           # Clear only cache"
    echo "  $0 faiss           # Clear only FAISS indexes"
    echo "  $0 tenant demo_tenant  # Clear cache for demo_tenant"
}

# Function to check prerequisites
check_prerequisites() {
    # Check if we're in the right directory
    if [ ! -f "$BACKEND_DIR/clear_embedding_cache.py" ]; then
        print_error "Backend scripts not found. Make sure you're running this from the project root."
        exit 1
    fi
    
    # Check if Python is available
    if ! command -v python &> /dev/null; then
        print_error "Python is not available. Please ensure Python is installed and in PATH."
        exit 1
    fi
    
    # Check if we can access the backend directory
    if [ ! -d "$BACKEND_DIR" ]; then
        print_error "Backend directory not found: $BACKEND_DIR"
        exit 1
    fi
}

# Main function
main() {
    local option="${1:-all}"
    local tenant_id="$2"
    
    # Handle help
    if [ "$option" = "-h" ] || [ "$option" = "--help" ]; then
        show_usage
        exit 0
    fi
    
    # Check prerequisites
    check_prerequisites
    
    echo "🧹 Embedding Cleanup Tool"
    echo "========================="
    
    case "$option" in
        "cache")
            clear_embedding_cache
            ;;
        "faiss")
            clear_faiss_indexes
            ;;
        "tenant")
            if [ -z "$tenant_id" ]; then
                print_error "Tenant ID required for tenant-specific clearing"
                echo ""
                show_usage
                exit 1
            fi
            clear_embedding_cache "$tenant_id"
            ;;
        "all"|"")
            clear_embedding_cache
            clear_faiss_indexes
            ;;
        *)
            print_error "Unknown option: $option"
            echo ""
            show_usage
            exit 1
            ;;
    esac
    
    echo ""
    print_status "Cleanup completed!"
    print_info "Next steps:"
    echo "  - Restart your application if it's running"
    echo "  - New embeddings will be generated on first use"
}

# Run main function with all arguments
main "$@"