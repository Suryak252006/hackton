@echo off
echo ========================================
echo   FacePlay — Setup
echo ========================================
echo.

:: Check Python version
python --version 2>nul
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.11 from python.org
    pause
    exit /b 1
)

:: Create virtual environment
echo Creating virtual environment...
python -m venv .venv

:: Activate and install
echo Installing dependencies...
call .venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

echo.
echo ========================================
echo   Setup complete!
echo   Run:  .venv\Scripts\activate
echo         python launcher.py
echo ========================================
pause
