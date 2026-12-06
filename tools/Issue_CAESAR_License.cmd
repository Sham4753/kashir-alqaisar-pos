@echo off
setlocal EnableExtensions DisableDelayedExpansion
REM Vendor-only. Select the encrypted key each time; no key path or password is stored.
title CAESAR POS - License Issuer
powershell.exe -NoLogo -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0Issue_CAESAR_License.ps1"
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
