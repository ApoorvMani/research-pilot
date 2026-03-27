@echo off
REM ResearchPilot Launcher - Place this anywhere or add a shortcut to it
set "PROJECT_DIR=%~dp0"

echo Starting ResearchPilot GUI...
echo ================================================

REM Start backend
start "ResearchPilot Backend" cmd /k "cd /d "%PROJECT_DIR%research-pilot-gui\backend" && python -m uvicorn main:app --host 127.0.0.1 --port 8000"

timeout /t 3 /nobreak > nul

REM Start frontend
start "ResearchPilot Frontend" cmd /k "cd /d "%PROJECT_DIR%research-pilot-gui\frontend" && npm run dev"

echo.
echo ================================================
echo ResearchPilot is running!
echo Backend API:   http://localhost:8000
echo Frontend UI:   http://localhost:5173
echo.
echo Close the two server windows to stop the servers
pause
