@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -c "import flask, pypdf, pymupdf" >nul 2>&1
if errorlevel 1 (
  echo Installing required packages. Internet is needed for the first installation.
  python -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
python launcher.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check the console and instance log.
pause
exit /b 1
