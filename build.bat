@echo off
REM Rebuild AutoType.exe with PyInstaller.
REM Usage: double-click, or run 'build.bat' in a terminal.
cd /d "%~dp0"
python -m PyInstaller --onefile --windowed --name AutoType --icon icon.ico --add-data "icon.ico;." --clean autotype.py
if errorlevel 1 (
    echo.
    echo [FAIL] Build failed. See output above.
    pause
    exit /b 1
)
echo.
echo [OK] Output: %~dp0dist\AutoType.exe
pause