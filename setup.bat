@echo off
REM One-time setup: creates a private Python environment and installs the libraries.
cd /d "%~dp0"
echo Creating virtual environment...
python -m venv .venv
if errorlevel 1 (
  echo.
  echo Python was not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
echo Installing libraries (takes 1-3 minutes)...
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo Setup finished. Now open the .env file in Notepad and paste your API key.
pause
