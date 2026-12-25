@echo off
cd /d "%~dp0\.."
py -3.11 -m venv .venv || (echo Python 3.11 64-bit is required: https://www.python.org/downloads/ & exit /b 1)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements-dev.txt || exit /b 1
echo Setup complete. Run scripts\run.bat
