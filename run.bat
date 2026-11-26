@echo off
REM Starts the web app. Your browser opens automatically.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run app.py
pause
