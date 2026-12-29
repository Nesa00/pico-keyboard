@echo off
setlocal
rem Copies the project to the Pico: safe mode, wait for the drive, copy, reboot.
rem Change DRIVE if Windows gives the KEYBOARD drive another letter.
set "DRIVE=E:"
set "WAIT_SECONDS=30"

rem The drive is only visible in safe mode, so skip that step if it is already there.
call :is_pico
if not errorlevel 1 goto copy

echo [1/3] Entering safe mode...
call "%~dp0safe-mode.bat"
if errorlevel 1 (
    echo Could not reach the Pico. Check the cable and close any open terminal.bat window.
    goto fail
)

echo Waiting for %DRIVE% ...
set /a tries=0
:wait
call :is_pico
if not errorlevel 1 goto copy
set /a tries+=1
if %tries% geq %WAIT_SECONDS% (
    echo No Pico W drive named KEYBOARD on %DRIVE% after %WAIT_SECONDS% seconds. Nothing was copied.
    echo If KEYBOARD has another letter, change DRIVE at the top of this file.
    goto fail
)
call :sleep 1
goto wait

:copy
echo [2/3] Copying files to %DRIVE% ...
robocopy "%~dp0.." %DRIVE%\ /E /XX /FFT /R:3 /W:1 /NP /NJH /NJS /NDL ^
    /XD .git .claude docs scripts __pycache__ ^
    /XF *.md *.example .gitignore pin-gen.py boot_out.txt
rem robocopy: 4 or more means something was not copied
if errorlevel 4 (
    echo Copy failed. The Pico was not rebooted.
    goto fail
)

rem Let the Pico finish writing to flash before the reset
call :sleep 5

echo [3/3] Rebooting...
call "%~dp0reboot.bat"
if errorlevel 1 (
    echo Files were copied, but the reboot failed. Unplug the Pico and plug it back in.
    goto fail
)
echo Upload finished.
pause
exit /b 0

:fail
pause
exit /b 1

rem Must be named KEYBOARD and be a Pico W, so .env never goes to another drive or board
:is_pico
vol %DRIVE% 2>nul | findstr /i "KEYBOARD" >nul || exit /b 1
findstr /c:"Board ID:raspberry_pi_pico_w" %DRIVE%\boot_out.txt >nul 2>&1
exit /b %errorlevel%

:sleep
set /a pings=%1+1
ping -n %pings% 127.0.0.1 >nul
exit /b 0
