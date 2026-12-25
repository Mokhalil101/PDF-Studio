@echo off
cd /d "%~dp0\.."
if not exist .venv (echo Run scripts\setup.bat first & exit /b 1)
.venv\Scripts\python -m pytest -q || exit /b 1
.venv\Scripts\python -m PyInstaller --noconfirm --clean PDFStudio.spec || exit /b 1
dist\PDFStudio\PDFStudio.exe --smoke-test || (echo Smoke test failed & exit /b 1)
set "NSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if exist "%NSIS%" ("%NSIS%" installer\PDFStudio.nsi) else (echo NSIS not found - install it from https://nsis.sourceforge.io to create the installer)
