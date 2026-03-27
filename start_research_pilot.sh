#!/bin/bash
# ResearchPilot GUI Startup Script
# This script starts both the backend and frontend servers

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/research-pilot-gui/backend"
FRONTEND_DIR="$SCRIPT_DIR/research-pilot-gui/frontend"

echo "Starting ResearchPilot GUI..."
echo "================================"

# Start backend in background
echo "Starting backend (FastAPI)..."
cd "$BACKEND_DIR"
python -m uvicorn main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!
echo "Backend started with PID: $BACKEND_PID"

# Wait a moment for backend to start
sleep 2

# Start frontend in background
echo "Starting frontend (Vite)..."
cd "$FRONTEND_DIR"
npm run dev &
FRONTEND_PID=$!
echo "Frontend started with PID: $FRONTEND_PID"

echo ""
echo "================================"
echo "ResearchPilot is running!"
echo "Backend API:   http://localhost:8000"
echo "Frontend UI:   http://localhost:5173"
echo ""
echo "Press Ctrl+C to stop both servers"

# Wait for user to press Ctrl+C
trap "echo ''; echo 'Stopping servers...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT

wait