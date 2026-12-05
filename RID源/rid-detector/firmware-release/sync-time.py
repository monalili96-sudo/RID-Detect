# sync-time.py - 通过 USB 串口给 H589 校时 (批量刷机流水线用)
# 用法: python sync-time.py COM6
# 效果: 发送 {"cmd":"time","ts":当前毫秒} -> H589 屏幕右上角显示北京时间
import sys
import time

try:
    import serial
except ImportError:
    sys.exit("[ERROR] pyserial 未安装, 请用 PlatformIO 的 python: "
             "C:\\Users\\lee\\.platformio\\penv\\Scripts\\python.exe")

port = sys.argv[1] if len(sys.argv) > 1 else "COM6"

ts = int(time.time() * 1000)
cmd = '{"cmd":"time","ts":%d}\n' % ts

try:
    ser = serial.Serial(port, 115200, timeout=2)
except Exception as e:
    sys.exit("[ERROR] 无法打开 %s: %s (检查端口是否被占用)" % (port, e))

time.sleep(0.3)          # 等板子串口就绪
ser.write(cmd.encode())  # 发送校时命令
time.sleep(0.5)
ser.close()

print("[OK] 校时命令已发送到 %s" % port)
print("     时间戳: %d (%s)" % (ts, time.strftime("%Y-%m-%d %H:%M:%S")))
print("     检查 H589 屏幕右上角是否显示北京时间")
