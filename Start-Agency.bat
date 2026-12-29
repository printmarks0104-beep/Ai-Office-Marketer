@echo off
setlocal enabledelayedexpansion
title Local AI Marketing Agency - Launcher

echo ============================================================
echo   Local AI Marketing Agency (v1.0 - Hybrid Multi-Agent)
echo   CPU-First | Ryzen 3 / 16GB RAM Ready | Zero Cloud Required
echo ============================================================

cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found on PATH. Install Python from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] Creating local Python virtual environment (.venv)...
    python -m venv .venv
)

call ".venv\Scripts\activate.bat"

echo [SETUP] Checking Python dependencies...
python -c "import fastapi, uvicorn, sqlalchemy, PIL, cv2, psutil, httpx, cryptography" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Installing requirements.txt...
    pip install --upgrade pip
    pip install -r requirements.txt
)

if not exist "frontend\dist\index.html" (
    where npm >nul 2>nul
    if not errorlevel 1 (
        echo [SETUP] Building frontend production bundle...
        pushd frontend
        call npm install
        call npm run build
        popd
    ) else (
        echo [WARN] npm not found and frontend\dist is missing. Backend API will still start.
    )
)

echo [CHECK] Running dependency preflight...
python scripts\check_dependencies.py

echo.
echo [START] Launching Local AI Marketing Agency at http://127.0.0.1:8000
echo         Press Ctrl+C in this window to stop the server cleanly.
start "" "http://127.0.0.1:8000"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
