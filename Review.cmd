@echo off
setlocal
cd /d "%~dp0"
set "POP_TEST_HOME="
set "POP_DEV_HOME=%~dp0.dev"
if exist "dist\POP\POP.exe" (
    start "" "dist\POP\POP.exe" --dev
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" if exist "ui\dist\index.html" (
    start "" ".venv\Scripts\pythonw.exe" "desktop.py" --dev
    exit /b
)
echo POP needs the local build. See README.md.
pause
