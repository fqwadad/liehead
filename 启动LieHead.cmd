@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Python virtual environment is missing. Create .venv and install requirements.txt first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" start.py
if errorlevel 1 echo LieHead did not start successfully.
echo LieHead has stopped.
pause
