@echo off
cd /d "%~dp0\.."
if not exist .venv (echo Run scripts\setup.bat first & exit /b 1)
start "" .venv\Scripts\pythonw main.py %*
