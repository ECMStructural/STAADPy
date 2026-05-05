@echo off
setlocal enabledelayedexpansion

echo ============================================
echo   STAADPy Build Script — PyInstaller
echo ============================================
echo.

cd /d "%~dp0"

:: ---- Step 1: Create clean venv ----
if exist build_venv (
    echo Removing old build venv...
    rmdir /s /q build_venv
)

echo [1/5] Creating build virtual environment...
python -m venv build_venv
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ and add to PATH.
    pause
    exit /b 1
)

call build_venv\Scripts\activate

:: ---- Step 2: Install dependencies ----
echo [2/5] Installing dependencies...
pip install --upgrade pip setuptools wheel >nul 2>&1
pip install -r requirements_build.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

:: Install the openstaad package from the source repo
pip install -e "..\STAADPy"
if errorlevel 1 (
    echo WARNING: Could not install openstaad in editable mode. Continuing...
)

:: Install the openstaadpy package (required by generator.py)
pip install "..\STAADPy\References\OpenSTAADPy\Setup\openstaadpy-25.0.1.1-py3-none-any.whl"
if errorlevel 1 (
    echo WARNING: Could not install openstaadpy wheel. Continuing...
)

:: ---- Step 3: Install Playwright Chromium ----
echo [3/5] Installing Playwright Chromium browser...
playwright install chromium
if errorlevel 1 (
    echo WARNING: Playwright Chromium install failed. PDF export may not work.
)

:: ---- Step 4: Run PyInstaller ----
echo [4/5] Building with PyInstaller...
pyinstaller staadpy.spec --clean --noconfirm
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    pause
    exit /b 1
)

:: ---- Step 5: Copy extras into dist ----
echo [5/5] Copying distribution files...

:: Copy kaleido and its dependencies (excluded from PyInstaller analysis)
:: Choreographer auto-finds Edge/Chrome on Windows — no extra browser download needed
echo   Copying kaleido packages...
xcopy /E /I /Q /EXCLUDE:xcopy_excludes.txt "build_venv\Lib\site-packages\kaleido" "dist\STAADPy\_internal\kaleido" >nul 2>&1
xcopy /E /I /Q /EXCLUDE:xcopy_excludes.txt "build_venv\Lib\site-packages\choreographer" "dist\STAADPy\_internal\choreographer" >nul 2>&1
xcopy /E /I /Q /EXCLUDE:xcopy_excludes.txt "build_venv\Lib\site-packages\logistro" "dist\STAADPy\_internal\logistro" >nul 2>&1
xcopy /E /I /Q /EXCLUDE:xcopy_excludes.txt "build_venv\Lib\site-packages\platformdirs" "dist\STAADPy\_internal\platformdirs" >nul 2>&1

:: Copy setup_pdf.bat for end users
if exist setup_pdf.bat copy setup_pdf.bat dist\STAADPy\ >nul

:: Copy README
if exist README_DIST.txt copy README_DIST.txt dist\STAADPy\README.txt >nul

echo.
echo ============================================
echo   BUILD COMPLETE
echo   Output: dist\STAADPy\
echo   Executable: dist\STAADPy\STAADPy.exe
echo ============================================
echo.

:: Test launch
set /p TESTRUN="Test run the app now? (y/n): "
if /i "%TESTRUN%"=="y" (
    echo Starting STAADPy...
    start "" "dist\STAADPy\STAADPy.exe"
)

pause
