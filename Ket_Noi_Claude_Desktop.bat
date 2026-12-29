@echo off
chcp 65001 >nul
title Cai dat va Ket noi Claude Desktop voi Tram Hoc Tap AI
cd /d "%~dp0"

echo ====================================================================
echo   KET NOI CLAUDE DESKTOP (MCP) VOI F:\Quan-Li-Hoc-Tap-AI
echo ====================================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Dang tao moi truong Python .venv...
    python -m venv .venv
)

echo [1/4] Kiem tra va cai dat SDK ket noi Claude Desktop ^(mcp^)...
".venv\Scripts\python.exe" -c "import mcp" >nul 2>nul
if %errorlevel% neq 0 (
    ".venv\Scripts\pip.exe" install -r requirements.txt
)

echo [2/4] Kiem tra ung dung Claude Desktop tren Windows...
set "CLAUDE_INSTALLED=0"
if exist "%LOCALAPPDATA%\AnthropicClaude\claude.exe" set "CLAUDE_INSTALLED=1"
powershell -NoProfile -Command "if (Get-AppxPackage *Claude*) { exit 0 } else { exit 1 }" >nul 2>nul
if %errorlevel% equ 0 set "CLAUDE_INSTALLED=1"

if "%CLAUDE_INSTALLED%"=="0" (
    echo [!] Chua tim thay Claude Desktop tren may. Dang tu dong tai va cai dat qua Winget...
    winget install -e --id Anthropic.Claude --accept-package-agreements --accept-source-agreements
)

echo [3/4] Dang cau hinh MCP Server truc tiep vao Claude Desktop...
".venv\Scripts\python.exe" "%~dp0backend\setup_claude_desktop.py"

echo.
echo [4/4] Hoan tat! Dang mo Claude Desktop va file Prompt mau...
start "" notepad.exe "%~dp0CLAUDE_DESKTOP_PROMPT.md"
taskkill /IM Claude.exe /F >nul 2>nul
timeout /t 2 >nul
if exist "%LOCALAPPDATA%\AnthropicClaude\claude.exe" (
    start "" "%LOCALAPPDATA%\AnthropicClaude\claude.exe"
) else (
    start "" explorer.exe "shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude"
)

echo.
echo ====================================================================
echo  HUONG DAN SU DUNG:
echo  1. Dang nhap tai khoan Claude tren cua so Claude Desktop vua mo.
echo  2. Copy doan Prompt trong file CLAUDE_DESKTOP_PROMPT.md va dan vao
echo     khung chat Claude Desktop de Claude tu dong doc va toi uu giao
echo     dien ^& tinh nang truc tiep tren o F:!
echo ====================================================================
pause
