@echo off
setlocal enabledelayedexpansion
title MyVoice Studio - AI Video Creator
cd /d "%~dp0"

echo ===================================================================
echo             MYVOICE STUDIO - LOCAL WINDOWS LAUNCHER
echo ===================================================================
echo.

:: 1. Check for Virtual Environment
if exist ".venv\Scripts\python.exe" (
    echo [OK] Found virtual environment in .venv
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    echo [INFO] Virtual environment not found. Checking Python installation...
    where python >nul 2>&1
    if !ERRORLEVEL! equ 0 (
        echo [INFO] Creating Python virtual environment...
        python -m venv .venv
        set "PYTHON_EXE=.venv\Scripts\python.exe"
        echo [INFO] Installing required packages...
        !PYTHON_EXE! -m pip install --upgrade pip
        !PYTHON_EXE! -m pip install -r requirements.txt
    ) else (
        echo [ERROR] Python was not found on your system!
        echo Please install Python 3.10+ from https://www.python.org/
        echo.
        pause
        exit /b 1
    )
)

:: 2. Check for FFmpeg
where ffmpeg >nul 2>&1
if !ERRORLEVEL! neq 0 (
    echo [WARNING] FFmpeg was not detected in PATH. Checking common install paths...
    if exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages" (
        for /r "%LOCALAPPDATA%\Microsoft\WinGet\Packages" %%i in (ffmpeg.exe) do (
            if exist "%%i" (
                echo [OK] Found FFmpeg in WinGet packages: %%~dpi
                set "PATH=%%~dpi;!PATH!"
                goto ffmpeg_found
            )
        )
    )
    echo [NOTE] Video export requires FFmpeg. You can install it via: winget install Gyan.FFmpeg.Essentials
)
:ffmpeg_found

echo.
echo [STARTING] Launching MyVoice Studio Web Dashboard...
echo [INFO] Opening in default web browser...
echo.

"!PYTHON_EXE!" main.py

if !ERRORLEVEL! neq 0 (
    echo.
    echo [ERROR] Application exited with an error code: !ERRORLEVEL!
    pause
)
