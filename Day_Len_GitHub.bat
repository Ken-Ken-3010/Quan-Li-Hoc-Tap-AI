@echo off
chcp 65001 >nul
title Dong bo va Day du an len GitHub
cd /d "%~dp0"

set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
if not exist "%GIT_EXE%" set "GIT_EXE=git"

echo ==============================================================
echo      DONG BO KHO LUU TRU F:\Quan-Li-Hoc-Tap-AI LEN GITHUB
echo ==============================================================
echo.

"%GIT_EXE%" remote get-url origin >nul 2>nul
if %errorlevel% neq 0 (
    echo Nhap duong dan kho GitHub cua ban ^(VD: https://github.com/ten-ban/Quan-Li-Hoc-Tap-AI.git^):
    set /p REPO_URL="> GitHub URL: "
    if "%REPO_URL%"=="" (
        echo [X] Chua nhap URL. Huy thao tac.
        pause
        exit /b 1
    )
    "%GIT_EXE%" remote add origin "%REPO_URL%"
)

"%GIT_EXE%" add .
"%GIT_EXE%" commit -m "Cap nhat du an Tram Quan Li Hoc Tap AI" 2>nul
echo Dang day ma nguon len GitHub ^(nhanh main^)...
"%GIT_EXE%" push -u origin main

echo.
if %errorlevel% equ 0 (
    echo [OK] Da day ma nguon len GitHub thanh cong!
) else (
    echo [!] Neu lan dau dang nhap, hay xac thuc tai cua so trinh duyet GitHub vua bat len.
)
pause
