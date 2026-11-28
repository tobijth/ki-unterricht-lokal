@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "runtime_status=%ERRORLEVEL%"
if not "%runtime_status%"=="0" pause
exit /b %runtime_status%
