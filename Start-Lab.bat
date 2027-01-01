@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if "%~1"=="" echo KTB Lab - checking installation and local market data configuration...
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File ".\Run-Lab.ps1" %*
set "labExit=%ERRORLEVEL%"
popd
if not "%labExit%"=="0" (
    echo [ERROR] See docs\LAB.md and docs\MARKET_DATA.md for troubleshooting.
    if "%~1"=="" pause
)
exit /b %labExit%
