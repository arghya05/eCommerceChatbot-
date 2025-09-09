#!/bin/bash

# E-commerce Chatbot Stop Script
# This script stops both the backend and frontend services

set -e  # Exit on any error

echo "🛑 Stopping E-commerce Chatbot Application..."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to stop a process by PID
stop_process() {
    local pid=$1
    local name=$2
    
    if [ ! -z "$pid" ] && kill -0 $pid 2>/dev/null; then
        print_status "Stopping $name (PID: $pid)..."
        kill $pid
        
        # Wait up to 10 seconds for graceful shutdown
        for i in {1..10}; do
            if ! kill -0 $pid 2>/dev/null; then
                print_success "$name stopped gracefully"
                return 0
            fi
            sleep 1
        done
        
        # Force kill if still running
        if kill -0 $pid 2>/dev/null; then
            print_warning "Force killing $name..."
            kill -9 $pid 2>/dev/null || true
            sleep 1
            if ! kill -0 $pid 2>/dev/null; then
                print_success "$name force stopped"
            else
                print_error "Failed to stop $name"
                return 1
            fi
        fi
    else
        print_warning "$name is not running or PID not found"
    fi
}

# Function to stop processes by name (fallback method)
stop_by_name() {
    local process_name=$1
    local display_name=$2
    
    local pids=$(pgrep -f "$process_name" 2>/dev/null || true)
    
    if [ ! -z "$pids" ]; then
        print_status "Found $display_name processes: $pids"
        for pid in $pids; do
            stop_process $pid "$display_name"
        done
    fi
}

# Check if PID file exists
if [ -f ".chatbot_pids" ]; then
    print_status "Reading process IDs from .chatbot_pids..."
    source .chatbot_pids
    
    # Stop backend
    if [ ! -z "$BACKEND_PID" ]; then
        stop_process $BACKEND_PID "Backend"
    fi
    
    # Stop frontend
    if [ ! -z "$FRONTEND_PID" ]; then
        stop_process $FRONTEND_PID "Frontend"
    fi
    
    # Remove PID file
    rm -f .chatbot_pids
    print_status "Removed PID file"
else
    print_warning "PID file not found. Attempting to stop by process name..."
    
    # Fallback: stop by process name
    stop_by_name "uvicorn.*main:app" "Backend (uvicorn)"
    stop_by_name "next.*dev" "Frontend (Next.js dev)"
    stop_by_name "node.*next" "Frontend (Node.js)"
fi

# Additional cleanup: stop any remaining chatbot-related processes
print_status "Checking for any remaining processes..."

# Stop any remaining uvicorn processes on port 8000
UVICORN_PIDS=$(lsof -ti:8000 2>/dev/null || true)
if [ ! -z "$UVICORN_PIDS" ]; then
    print_status "Stopping processes on port 8000: $UVICORN_PIDS"
    for pid in $UVICORN_PIDS; do
        stop_process $pid "Process on port 8000"
    done
fi

# Stop any remaining Next.js processes on port 3000
NEXTJS_PIDS=$(lsof -ti:3000 2>/dev/null || true)
if [ ! -z "$NEXTJS_PIDS" ]; then
    print_status "Stopping processes on port 3000: $NEXTJS_PIDS"
    for pid in $NEXTJS_PIDS; do
        stop_process $pid "Process on port 3000"
    done
fi

print_success "🎉 Chatbot application stopped successfully!"

# Optional: Show status
echo ""
print_status "Port status:"
if lsof -i:8000 >/dev/null 2>&1; then
    print_warning "Port 8000 is still in use"
else
    print_success "Port 8000 is free"
fi

if lsof -i:3000 >/dev/null 2>&1; then
    print_warning "Port 3000 is still in use"
else
    print_success "Port 3000 is free"
fi

echo ""
print_status "To start the application again, run: ./start-chatbot.sh"