@echo off
setlocal
cd /d "%~dp0"
set "TROPA_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "TROPA_PYTHON=.venv\Scripts\python.exe"
"%TROPA_PYTHON%" setup_database.py
if errorlevel 1 exit /b 1
"%TROPA_PYTHON%" manage.py runserver
