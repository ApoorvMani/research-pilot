@echo off
REM ResearchPilot GUI Startup Script for Windows
REM This script starts both the backend and frontend servers

echo Starting ResearchPilot GUI...
echo ================================================

REM Start backend in new window
echo Starting backend (FastAPI)...
start "ResearchPilot Backend" cmd /k "cd /d %~dp0research-pilot-gui\backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000"

REM Wait for backend to start
timeout /t 3 /nobreak > nul

REM Start frontend in new window
echo Starting frontend (Vite)...
start "ResearchPilot Frontend" cmd /k "cd /d %~dp0research-pilot-gui\frontend && npm run dev"

echo.
echo ================================================
echo ResearchPilot is running!
echo Backend API:   http://localhost:8000
echo Frontend UI:   http://localhost:5173
echo.
echo Press any key to close this window (servers keep running)
pause > nul