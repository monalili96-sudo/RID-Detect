@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================================
echo  Flashing: esp32s3-v2 (RID Detect V2-CoreBoard 2.8" IPS)
echo  请先用 Type-C 数据线连接 ESP32-S3-N16R8 核心板 USB 口
echo ========================================================
echo.
where pio >nul 2>nul
if %errorlevel%==0 (
    pio run -e esp32s3-v2 -t upload
) else if exist "D:\tools\platformio\Scripts\pio.exe" (
    set "PLATFORMIO_CORE_DIR=D:\tools\platformio-core"
    "D:\tools\platformio\Scripts\pio.exe" run -e esp32s3-v2 -t upload
) else if exist "C:\Users\lee\.platformio\penv\Scripts\pio.exe" (
    "C:\Users\lee\.platformio\penv\Scripts\pio.exe" run -e esp32s3-v2 -t upload
) else (
    python -m platformio run -e esp32s3-v2 -t upload
)
echo.
echo ========================================================
echo  EXIT CODE: %errorlevel%  (0 = 烧录成功, 1 = 失败/未识别串口)
echo  提示: 若未自动进入下载模式, 请按住核心板 BOOT 键再短按 RST 后重试
echo ========================================================
pause
