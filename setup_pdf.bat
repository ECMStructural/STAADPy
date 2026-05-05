@echo off
echo ============================================
echo   STAADPy — PDF Export Setup
echo   Installing Chromium browser for PDF reports
echo ============================================
echo.
echo This only needs to run once.
echo.

cd /d "%~dp0"

:: Find the bundled Python in _internal
set PYTHON_EXE=_internal\python.exe
if not exist "%PYTHON_EXE%" (
    set PYTHON_EXE=python.exe
)

:: Run playwright install
"%PYTHON_EXE%" -m playwright install chromium
if errorlevel 1 (
    echo.
    echo ERROR: Chromium install failed.
    echo Try running this script as Administrator.
    echo.
) else (
    echo.
    echo SUCCESS: Chromium installed. PDF export is now available.
    echo.
)

pause
