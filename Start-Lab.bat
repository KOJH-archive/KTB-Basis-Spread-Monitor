@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File ".\Run-Lab.ps1" %*
set "labExit=%ERRORLEVEL%"
popd
if not "%labExit%"=="0" (
    echo [ERROR] KTB Lab failed. See docs\LAB.md
    if "%~1"=="" pause
)
exit /b %labExit%
