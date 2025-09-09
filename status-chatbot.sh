#!/bin/bash

# E-commerce Chatbot Status Script
# This script checks the status of both backend and frontend services

echo "📊 E-commerce Chatbot Status Check"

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
    echo -e "${GREEN}[✓]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

echo ""

# Check if PID file exists
if [ -f ".chatbot_pids" ]; then
    print_status "Reading process IDs from .chatbot_pids..."
    source .chatbot_pids
    
    # Check backend
    if [ ! -z "$BACKEND_PID" ] && kill -0 $BACKEND_PID 2>/dev/null; then
        print_success "Backend is running (PID: $BACKEND_PID)"
        BACKEND_RUNNING=true
    else
        print_error "Backend is not running (PID in file: $BACKEND_PID)"
        BACKEND_RUNNING=false
    fi
    
    # Check frontend
    if [ ! -z "$FRONTEND_PID" ] && kill -0 $FRONTEND_PID 2>/dev/null; then
        print_success "Frontend is running (PID: $FRONTEND_PID)"
        FRONTEND_RUNNING=true
    else
        print_error "Frontend is not running (PID in file: $FRONTEND_PID)"
        FRONTEND_RUNNING=false
    fi
else
    print_warning "PID file not found. Checking by port..."
    BACKEND_RUNNING=false
    FRONTEND_RUNNING=false
fi

echo ""
print_status "Port Status:"

# Check port 8000 (Backend)
if lsof -i:8000 >/dev/null 2>&1; then
    BACKEND_PORT_PID=$(lsof -ti:8000 2>/dev/null | head -1)
    print_success "Port 8000 (Backend) is in use by PID: $BACKEND_PORT_PID"
    BACKEND_RUNNING=true
else
    print_error "Port 8000 (Backend) is not in use"
fi

# Check port 3000 (Frontend)
if lsof -i:3000 >/dev/null 2>&1; then
    FRONTEND_PORT_PID=$(lsof -ti:3000 2>/dev/null | head -1)
    print_success "Port 3000 (Frontend) is in use by PID: $FRONTEND_PORT_PID"
    FRONTEND_RUNNING=true
else
    print_error "Port 3000 (Frontend) is not in use"
fi

echo ""
print_status "Service URLs:"

if [ "$BACKEND_RUNNING" = true ]; then
    print_success "Backend API: http://localhost:8000"
    print_success "API Documentation: http://localhost:8000/docs"
    
    # Test backend health
    if command -v curl >/dev/null 2>&1; then
        if curl -s http://localhost:8000/health >/dev/null 2>&1; then
            print_success "Backend health check: OK"
        else
            print_warning "Backend health check: Failed"
        fi
    fi
else
    print_error "Backend API: Not available"
fi

if [ "$FRONTEND_RUNNING" = true ]; then
    print_success "Frontend: http://localhost:3000"
else
    print_error "Frontend: Not available"
fi

echo ""
print_status "Log Files:"
if [ -f "logs/backend.log" ]; then
    BACKEND_LOG_SIZE=$(wc -l < logs/backend.log)
    print_success "Backend log: logs/backend.log ($BACKEND_LOG_SIZE lines)"
else
    print_warning "Backend log: Not found"
fi

if [ -f "logs/frontend.log" ]; then
    FRONTEND_LOG_SIZE=$(wc -l < logs/frontend.log)
    print_success "Frontend log: logs/frontend.log ($FRONTEND_LOG_SIZE lines)"
else
    print_warning "Frontend log: Not found"
fi

echo ""

# Overall status
if [ "$BACKEND_RUNNING" = true ] && [ "$FRONTEND_RUNNING" = true ]; then
    print_success "🎉 Chatbot application is fully operational!"
elif [ "$BACKEND_RUNNING" = true ] || [ "$FRONTEND_RUNNING" = true ]; then
    print_warning "⚠️  Chatbot application is partially running"
else
    print_error "❌ Chatbot application is not running"
fi

echo ""
print_status "Commands:"
print_status "  • Start: ./start-chatbot.sh"
print_status "  • Stop: ./stop-chatbot.sh"
print_status "  • Status: ./status-chatbot.sh"