@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================================
echo  Building: esp32s3-v2 (RID Detect V2-CoreBoard 2.8" IPS)
echo ========================================================
echo.
where pio >nul 2>nul
if %errorlevel%==0 (
    pio run -e esp32s3-v2
) else if exist "D:\tools\platformio\Scripts\pio.exe" (
    set "PLATFORMIO_CORE_DIR=D:\tools\platformio-core"
    "D:\tools\platformio\Scripts\pio.exe" run -e esp32s3-v2
) else if exist "C:\Users\lee\.platformio\penv\Scripts\pio.exe" (
    "C:\Users\lee\.platformio\penv\Scripts\pio.exe" run -e esp32s3-v2
) else (
    python -m platformio run -e esp32s3-v2
)
echo.
echo ========================================================
echo  EXIT CODE: %errorlevel%  (0 = 成功, 1 = 有报错)
echo  烧录命令: pio run -e esp32s3-v2 -t upload
echo ========================================================
pause
