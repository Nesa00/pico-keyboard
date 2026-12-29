@echo off
:loop
powershell -ExecutionPolicy Bypass -File "%~dp0terminal.ps1"
rem 0 means the user quit with Ctrl+Q
if not errorlevel 1 exit /b 0
echo Not connected. Press a key to try again, or close this window.
pause >nul
goto loop