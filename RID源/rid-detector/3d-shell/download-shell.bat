@echo off
REM 双击本文件即可下载 T-Display S3 的 3D 打印壳模型
REM 需要本机有互联网连接（WorkBuddy 沙箱内无法联网，请在本机直接运行）
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download-shell.ps1"
pause
