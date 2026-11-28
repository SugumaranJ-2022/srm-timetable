@echo off
title SRM Backend Server (FastAPI Port 8000)
cd /d "%~dp0"
echo ======================================================================
echo Starting SRM AI Timetable Management FastAPI Backend on Port 8000...
echo ======================================================================

:: Free port 8000 if held by a previous process
powershell -Command "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" >nul 2>&1

".\venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
pause
