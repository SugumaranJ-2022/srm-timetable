@echo off
title SRM Timetable System Launcher
cd /d "%~dp0"
echo ======================================================================
echo Launching SRM AI Smart Timetable System (Backend + Frontend)...
echo ======================================================================

:: Free port 8000 if held by a previous process
powershell -Command "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo Starting FastAPI Backend Server on http://localhost:8000 ...
start "SRM Backend (FastAPI :8000)" cmd /k ".\venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload"

echo Waiting 3 seconds for backend initialization...
timeout /t 3 /nobreak >nul

echo Starting Vite React Frontend on http://localhost:3000 ...
start "SRM Frontend (Vite :3000)" cmd /k "cd frontend && npm run dev"

echo.
echo ======================================================================
echo Both servers started!
echo Frontend: http://localhost:3000 (or http://localhost:5173)
echo Backend:  http://localhost:8000
echo Swagger:  http://localhost:8000/docs
echo ======================================================================
