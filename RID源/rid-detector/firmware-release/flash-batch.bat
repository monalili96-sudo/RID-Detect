@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
rem ============================================================
rem  RID Probe H589 (LILYGO T-Display S3) Batch Flasher
rem
rem  Usage:
rem    flash-batch.bat          -> batch mode: flash boards one
rem                                 after another (auto COM detect)
rem    flash-batch.bat COM7     -> flash a single board on COM7
rem
rem  Firmware: merged.bin (must sit next to this script)
rem ============================================================

set "PIO=C:\Users\lee\.platformio"
set "PY=%PIO%\penv\Scripts\python.exe"
set "ESP=%PIO%\packages\tool-esptoolpy\esptool.py"
set "FW=%~dp0merged.bin"
set "BAUD=921600"

if not exist "%FW%" (
  echo [ERROR] merged.bin not found next to this script.
  pause
  exit /b 1
)

if not exist "%PY%" (
  echo [ERROR] PlatformIO python not found at %PY%
  pause
  exit /b 1
)

if not "%1"=="" goto single

rem ---------------- batch mode ----------------
set /a n=0
:loop
set /a n+=1
echo.
echo ============================================
echo   Board #%n%
echo   Connect the board via USB, press Enter to
echo   flash. Type Q + Enter to quit.
echo ============================================
set "key="
set /p key=>
if /i "%key%"=="Q" exit /b 0

set "PORT="
for /f %%p in ('powershell -NoProfile -Command "[System.IO.Ports.SerialPort]::GetPortNames()"') do (
  if not defined PORT set "PORT=%%p"
)
if not defined PORT (
  echo [ERROR] No COM port found. Check USB cable and driver.
  goto loop
)
echo [INFO] Using port %PORT%
call :flash "%PORT%"
if errorlevel 1 (
  echo [ERROR] Flash FAILED for board #%n%. Reconnect and press Enter to retry.
  pause
  goto loop
)
echo.
echo [OK] Board #%n% flashed successfully.
echo      Unplug it and connect the next board.
goto loop

rem ---------------- single mode ----------------
:single
call :flash %1
if errorlevel 1 (
  echo [ERROR] Flash FAILED.
  pause
  exit /b 1
)
echo [OK] Flash complete.
pause
exit /b 0

rem ---------------- flash one board ----------------
:flash
"%PY%" "%ESP%" --chip esp32s3 --port %1 --baud %BAUD% --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size detect 0x0 "%FW%"
if errorlevel 1 exit /b 1
rem ---- auto time sync after flash (firmware supports USB serial time cmd) ----
echo [SYNC] Auto time sync on %1 ...
timeout /t 2 /nobreak >nul
"%PY%" "%~dp0sync-time.py" %1
rem ---- auto write SN (auto increment: CY+YYMM+01+seq3+checksum) ----
rem    custom SN: flash-batch.bat COM7 CY2608010002
if not "%SERNO%"=="" (
  echo [SN] Writing SN %SERNO% on %1 ...
  "%PY%" "%~dp0set-sn.py" %1 %SERNO%
) else (
  set /a NSN=%n%+1000
  echo [SN] Auto SN seq %NSN% on %1 ...
  "%PY%" "%~dp0set-sn.py" %1 -auto %NSN%
)
exit /b 0
