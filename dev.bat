@echo off

echo ============================================
echo   STAADPy - Dev Mode (Fast Launch)
echo ============================================
echo.

cd /d "%~dp0"

:: ---- Check if venv exists ----
if exist dev_venv\Scripts\python.exe goto :activate

:: ---- Create venv ----
echo [1/3] Creating dev virtual environment (one-time)...
python -m venv dev_venv
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ and add to PATH.
    pause
    exit /b 1
)
call dev_venv\Scripts\activate.bat

echo [2/3] Installing dependencies (one-time)...
dev_venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel >nul 2>&1
dev_venv\Scripts\python.exe -m pip install streamlit plotly numpy comtypes==1.4.15 python-docx lxml Pillow pywin32 kaleido playwright
dev_venv\Scripts\python.exe -m pip install -e "..\STAADPy"
dev_venv\Scripts\python.exe -m pip install "..\STAADPy\References\OpenSTAADPy\Setup\openstaadpy-25.0.1.1-py3-none-any.whl"
dev_venv\Scripts\playwright.exe install chromium

echo [3/3] Setup complete!
goto :run

:activate
call dev_venv\Scripts\activate.bat

:run
if not exist dev_venv\Scripts\streamlit.exe (
    echo ERROR: streamlit not found. Delete dev_venv folder and re-run this script.
    pause
    exit /b 1
)

echo.
echo   Starting STAADPy on http://localhost:8501
echo   Press Ctrl+C to stop.
echo ============================================
echo.

dev_venv\Scripts\streamlit.exe run "..\STAADPy\app\streamlit_app.py" --server.port 8501 --browser.gatherUsageStats false

echo.
echo   App stopped.
pause
