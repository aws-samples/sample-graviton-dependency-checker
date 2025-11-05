@echo off
REM Setup script for Graviton Dependency Checker (GDC) virtual environment

echo 🚀 Setting up Graviton Dependency Checker (GDC) virtual environment...

REM Check if Python 3 is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Error: Python 3 is required but not installed.
    echo Please install Python 3.10 or later and try again.
    pause
    exit /b 1
)

REM Check if Python 3.10 is available for virtual environment
python3.10 --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Error: Python 3.10 is required for the virtual environment.
    echo Please install Python 3.10 and try again.
    pause
    exit /b 1
)

REM Get Python 3.10 version
for /f "tokens=2" %%i in ('python3.10 --version 2^>^&1') do set PYTHON310_VERSION=%%i
echo 📍 Found Python %PYTHON310_VERSION% for virtual environment

REM Create virtual environment with Python 3.10
echo 📦 Creating virtual environment with Python 3.10...
python3.10 -m venv venv

REM Activate virtual environment
echo 🔧 Activating virtual environment...
call venv\Scripts\activate.bat

REM Upgrade pip
echo ⬆️  Upgrading pip...
python -m pip install --upgrade pip

REM Install the package in development mode
echo 📥 Installing GDC and dependencies...
pip install -e .



echo.
echo ✅ Setup complete!
echo.
echo To use GDC:
echo   1. Activate the virtual environment:
echo      venv\Scripts\activate.bat
echo.
echo   2. Run GDC with the 'gdc' command:
echo      gdc examples\requirements.txt
echo      gdc examples\package.json
echo      gdc examples\pom.xml
echo.
echo   3. To deactivate the virtual environment:
echo      deactivate
echo.
echo 🎉 Happy dependency checking!
pause