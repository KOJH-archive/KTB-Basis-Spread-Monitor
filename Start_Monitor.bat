@echo off
setlocal
cd /d "%~dp0"

if not exist "templates\KTB_Example.xlsx" (
    echo [ERROR] templates\KTB_Example.xlsx not found.
    pause
    exit /b 1
)

if not exist "build.ps1" (
    echo [ERROR] build.ps1 not found.
    pause
    exit /b 1
)

echo Opening the example Excel workbook...
start "" "templates\KTB_Example.xlsx"

echo Building and starting KTB Alerts...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -Run
if errorlevel 1 (
    echo.
    echo [ERROR] Build or launch failed.
    pause
    exit /b 1
)

endlocal
