@echo off
chcp 65001 >nul
title Tram Quan Li Hoc Tap va Du An AI
cd /d "%~dp0"

echo ==============================================================
echo      TRAM QUAN LI HOC TAP ^& DU AN AI (GEMINI FREE AGENT)
echo ==============================================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [!] Chua tim thay Python tren may nay. Dang thu cai Python 3.12 qua Winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    if %errorlevel% neq 0 (
        echo [X] Vui long tai va cai Python 3.11+ tai https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Lan dau khoi chay tren thiet bi nay: Dang tao moi truong ao .venv...
    python -m venv .venv
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, yt_dlp" >nul 2>nul
if %errorlevel% neq 0 (
    echo [2/3] Dang cai dat cac thu vien can thiet...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\pip.exe" install -r requirements.txt
)

echo [3/3] Dang khoi dong may chu Web va mo tren Chrome (http://localhost:8000)...
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; if (Test-Path 'C:\Program Files\Google\Chrome\Application\chrome.exe') { Start-Process 'C:\Program Files\Google\Chrome\Application\chrome.exe' 'http://localhost:8000' } else { Start-Process 'http://localhost:8000' }"

".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
