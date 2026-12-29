# Local AI Marketing Agency — Windows 10/11 PowerShell Launcher
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Local AI Marketing Agency (v1.0 - Hybrid Multi-Agent)" -ForegroundColor Cyan
Write-Host "  CPU-First | Low Resource Mode Ready | Asia/Manila Default" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 3.10+ is required on PATH. Download from https://www.python.org/downloads/"
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[SETUP] Creating virtual environment (.venv)..." -ForegroundColor Yellow
    python -m venv .venv
}

$venvPy = ".\.venv\Scripts\python.exe"
$venvPip = ".\.venv\Scripts\pip.exe"

& $venvPy -c "import fastapi, uvicorn, sqlalchemy, PIL, cv2, psutil, httpx, cryptography" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[SETUP] Installing Python dependencies from requirements.txt..." -ForegroundColor Yellow
    & $venvPip install --upgrade pip
    & $venvPip install -r requirements.txt
}

if (-not (Test-Path "frontend\dist\index.html") -and (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "[SETUP] Building React + Three.js production bundle..." -ForegroundColor Yellow
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
}

Write-Host "[CHECK] Running dependency preflight..." -ForegroundColor Green
& $venvPy scripts\check_dependencies.py

Write-Host "[START] Opening http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process "http://127.0.0.1:8000"
& $venvPy -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
