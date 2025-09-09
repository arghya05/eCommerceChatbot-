#!/bin/bash

# Start E-commerce Chatbot in Debug Mode
# This script starts both backend and frontend with debug logging enabled

echo "🔍 Starting E-commerce Chatbot in DEBUG MODE"
echo "============================================="

# Set debug environment variables
export DEBUG=true
export ENVIRONMENT=development
export PYTHONPATH="${PYTHONPATH}:$(pwd)/backend"

# Create logs directory if it doesn't exist
mkdir -p logs

# Function to cleanup on exit
cleanup() {
    echo ""
    echo "🛑 Stopping debug session..."
    if [ -f .chatbot_pids ]; then
        echo "[INFO] Reading process IDs from .chatbot_pids..."
        while IFS= read -r line; do
            if [[ $line == backend_pid=* ]]; then
                backend_pid=${line#backend_pid=}
                if kill -0 "$backend_pid" 2>/dev/null; then
                    echo "[INFO] Stopping backend (PID: $backend_pid)..."
                    kill "$backend_pid"
                fi
            elif [[ $line == frontend_pid=* ]]; then
                frontend_pid=${line#frontend_pid=}
                if kill -0 "$frontend_pid" 2>/dev/null; then
                    echo "[INFO] Stopping frontend (PID: $frontend_pid)..."
                    kill "$frontend_pid"
                fi
            fi
        done < .chatbot_pids
        rm -f .chatbot_pids
    fi
    exit 0
}

# Set trap for cleanup
trap cleanup SIGINT SIGTERM

echo "[INFO] Activating Python virtual environment..."
source venv/bin/activate

echo "[INFO] Starting backend with debug logging..."
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000 --log-level debug > ../logs/backend-debug.log 2>&1 &
backend_pid=$!
cd ..

echo "[INFO] Backend started with PID: $backend_pid"
echo "[INFO] Backend debug logs: logs/backend-debug.log"

# Wait a moment for backend to start
sleep 3

echo "[INFO] Starting frontend..."
cd frontend
npm run dev > ../logs/frontend-debug.log 2>&1 &
frontend_pid=$!
cd ..

echo "[INFO] Frontend started with PID: $frontend_pid"
echo "[INFO] Frontend debug logs: logs/frontend-debug.log"

# Save PIDs for cleanup
echo "backend_pid=$backend_pid" > .chatbot_pids
echo "frontend_pid=$frontend_pid" >> .chatbot_pids

echo ""
echo "🎉 Debug mode started successfully!"
echo ""
echo "📊 Debug Information:"
echo "   - Backend: http://localhost:8000"
echo "   - Frontend: http://localhost:3000"
echo "   - Debug Health: http://localhost:8000/debug/health"
echo "   - Recent Logs: http://localhost:8000/debug/logs/recent"
echo "   - Cache Stats: http://localhost:8000/debug/cache/stats"
echo "   - RAG Stats: http://localhost:8000/debug/rag/stats"
echo ""
echo "📝 Log Files:"
echo "   - Backend Debug: logs/backend-debug.log"
echo "   - Frontend Debug: logs/frontend-debug.log"
echo "   - Application Debug: logs/debug.log"
echo ""
echo "🔍 Debug Commands:"
echo "   - tail -f logs/debug.log          # Watch debug logs"
echo "   - tail -f logs/backend-debug.log  # Watch backend logs"
echo "   - curl localhost:8000/debug/health # Check debug status"
echo ""
echo "Press Ctrl+C to stop debug session..."

# Wait for processes
wait