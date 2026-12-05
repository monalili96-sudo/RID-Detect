@echo off
cd /d C:\Users\lee\WorkBuddy\2026-08-11-15-57-32\rid-detector\firmware
echo ============================================
echo  Building: t-display-s3 (H589 / T-Display S3)
echo ============================================
echo.
C:\Users\lee\.platformio\penv\Scripts\pio.exe run -e t-display-s3
echo.
echo ============================================
echo  EXIT CODE: %errorlevel%
echo  (0 = 成功, 1 = 有报错)
echo ============================================
pause
