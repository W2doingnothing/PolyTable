@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0TableChorus.exe" (
    start "" "%~dp0TableChorus.exe"
    exit /b
)
if not exist ".venv\Scripts\pythonw.exe" (
    echo Create the .venv environment first. See README.md.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
