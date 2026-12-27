@echo off
title Ultimate Chess Battle - Desktop
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo Failed to start desktop app. Make sure Python 3 is installed and on PATH.
    pause
)
