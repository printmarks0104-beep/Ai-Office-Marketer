@echo off
setlocal
title Local AI Marketing Agency - Launcher

echo ============================================================
echo   Local AI Marketing Agency v1.0 - Hybrid Multi-Agent
echo   CPU-First ^| Ryzen 3 / 16GB RAM Ready ^| Zero Cloud Required
echo ============================================================

cd /d "%~dp0"

set PY_CMD=
where python >nul 2>nul && set PY_CMD=python
if "%PY_CMD%"=="" where py >nul 2>nul && set PY_CMD=py -3
if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.10+ was not found on PATH.
    echo Install Python from https://www.python.org/downloads/ and check Add Python to PATH.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] Creating local Python virtual environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo [SETUP] Checking Python dependencies...
python -c "import fastapi, uvicorn, sqlalchemy, PIL, cv2, psutil, httpx, cryptography" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Installing requirements.txt...
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install Python dependencies.
        pause
        exit /b 1
    )
)

echo [CHECK] Running dependency preflight...
python scripts\check_dependencies.py

echo.
echo [START] Launching Local AI Marketing Agency at http://127.0.0.1:8000
echo         Keep this window open. Press Ctrl+C to stop the server.
start "" "http://127.0.0.1:8000"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
