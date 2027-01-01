@echo off
setlocal

echo ==========================================
echo   Star-Light Installer (Windows)
echo ==========================================

where python >nul 2>nul
if errorlevel 1 (
    echo Error: Python 3.10+ was not found in PATH.
    exit /b 1
)

echo [1/3] Creating virtual environment in .venv...
python -m venv .venv
call .venv\Scripts\activate.bat

echo [2/3] Installing minimal dependencies (PyQt6, pyqtgraph, numpy)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo [3/3] Verifying project SHA-256 checksums...
python -m methods.integrity --verify

echo.
echo Installation complete! Launch Star-Light with:
echo   .venv\Scripts\python main.py
endlocal
