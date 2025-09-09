#!/bin/bash

# E-commerce Chatbot Startup Script
# This script starts both the backend and frontend services

set -e  # Exit on any error

echo "🚀 Starting E-commerce Chatbot Application..."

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

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    print_error "Virtual environment not found. Please run setup first."
    exit 1
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    print_warning ".env file not found. Copying from template..."
    if [ -f ".env.template" ]; then
        cp .env.template .env
        print_warning "Please configure your API keys in .env file"
    else
        print_error ".env.template not found. Please create .env file manually."
        exit 1
    fi
fi

# Check if frontend dependencies are installed
if [ ! -d "frontend/node_modules" ]; then
    print_warning "Frontend dependencies not found. Installing..."
    cd frontend
    npm install
    cd ..
    print_success "Frontend dependencies installed"
fi

# Create logs directory
mkdir -p logs

# Function to cleanup background processes
cleanup() {
    print_status "Shutting down services..."
    if [ ! -z "$BACKEND_PID" ]; then
        kill $BACKEND_PID 2>/dev/null || true
        print_status "Backend stopped"
    fi
    if [ ! -z "$FRONTEND_PID" ]; then
        kill $FRONTEND_PID 2>/dev/null || true
        print_status "Frontend stopped"
    fi
    exit 0
}

# Set up signal handlers
trap cleanup SIGINT SIGTERM

# Start backend server
print_status "Starting backend server..."
source venv/bin/activate
cd backend

# Start backend in background and capture PID
python -m uvicorn main:app --host 0.0.0.0 --port 8000 > ../logs/backend.log 2>&1 &
BACKEND_PID=$!
cd ..

# Wait a moment for backend to start
sleep 3

# Check if backend is running
if ! kill -0 $BACKEND_PID 2>/dev/null; then
    print_error "Backend failed to start. Check logs/backend.log for details."
    exit 1
fi

print_success "Backend server started (PID: $BACKEND_PID)"
print_status "Backend running at: http://localhost:8000"
print_status "API docs available at: http://localhost:8000/docs"

# Start frontend server
print_status "Starting frontend server..."
cd frontend

# Start frontend in background and capture PID
npm run dev > ../logs/frontend.log 2>&1 &
FRONTEND_PID=$!
cd ..

# Wait a moment for frontend to start
sleep 5

# Check if frontend is running
if ! kill -0 $FRONTEND_PID 2>/dev/null; then
    print_error "Frontend failed to start. Check logs/frontend.log for details."
    cleanup
    exit 1
fi

print_success "Frontend server started (PID: $FRONTEND_PID)"
print_status "Frontend running at: http://localhost:3000"

# Save PIDs to file for stop script
echo "BACKEND_PID=$BACKEND_PID" > .chatbot_pids
echo "FRONTEND_PID=$FRONTEND_PID" >> .chatbot_pids

print_success "🎉 Chatbot application is now running!"
echo ""
print_status "Services:"
print_status "  • Frontend: http://localhost:3000"
print_status "  • Backend API: http://localhost:8000"
print_status "  • API Documentation: http://localhost:8000/docs"
echo ""
print_status "Logs:"
print_status "  • Backend: logs/backend.log"
print_status "  • Frontend: logs/frontend.log"
echo ""
print_status "To stop the application, run: ./stop-chatbot.sh"
print_status "Or press Ctrl+C to stop both services"

# Keep script running and wait for signals
wait