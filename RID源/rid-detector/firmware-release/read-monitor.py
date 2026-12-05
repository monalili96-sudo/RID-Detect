# -*- coding: utf-8 -*-
# read-monitor.py - H589 侦测监控器
# 用法: python read-monitor.py [COM口] [超时秒数(默认30)]
# 功能: ①显示时间戳+彩色分类日志 ②统计侦测到的目标 ③断流报警(侦测中断)
#       ④Ctrl+C 退出后输出统计汇总
import sys
import time
import datetime
import json

try:
    import serial
except ImportError:
    sys.exit("[ERROR] pyserial 未安装. 请用: C:\\Users\\lee\\.platformio\\penv\\Scripts\\python.exe")

port = sys.argv[1] if len(sys.argv) > 1 else "COM6"
timeout_s = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0


def open_serial(p, retries=20):
    for i in range(retries):
        try:
            return serial.Serial(p, 115200, timeout=1)
        except Exception:
            time.sleep(0.5)
    return None


ser = open_serial(port)
if not ser:
    sys.exit("[ERROR] 无法打开 %s: 检查端口/是否被占用" % port)

print("=" * 62)
print("  H589 侦测监控器  |  %s  |  断流报警阈值: %.0f 秒" % (port, timeout_s))
print("  启动日志出现 = 服务启动 | 目标JSON行 = 侦测到无人机")
print("=" * 62)

def now_str():
    return datetime.datetime.now().strftime("%H:%M:%S")

start = time.time()
target_lines = 0
startup_ok = False
last_data = time.time()
last_warn = 0   # 上次报警时间戳(60 秒去抖, 不重置 last_data)
line_buf = ""

try:
    while True:
        try:
            ch = ser.read(1)
        except serial.SerialException:
            # ESP32-S3 USB-CDC 复位时断开, 自动重连
            print("[%s] [重连] 串口断开(按了RST?), 3秒后自动重连..." % now_str())
            time.sleep(3)
            try:
                ser.close()
            except Exception:
                pass
            ser = open_serial(port)
            if not ser:
                print("[%s] [重连] 失败, 请重新运行脚本" % now_str())
                break
            print("[%s] [重连] 已恢复, 继续监听..." % now_str())
            continue
        if not ch:
            continue
        c = ch.decode("utf-8", errors="replace")
        line_buf += c
        if c != "\n":
            continue
        line = line_buf.strip()
        line_buf = ""
        if not line:
            continue

        t = now_str()
        # 分类显示
        if "RID 侦测验证机" in line:
            startup_ok = True
            print("[%s] [启动] %s" % (t, line))
        elif line.startswith("{"):
            # 严格 JSON: 串口切碎的半截行 json.loads 会失败 → 静默丢弃
            try:
                obj = json.loads(line)
            except Exception:
                continue
            # 只显示完整目标行: t=="d" 且 mac/id 都有内容(SN 判定)
            if obj.get("t") == "d" and obj.get("mac") and obj.get("id"):
                target_lines += 1
                last_data = time.time()
                print("[%s] [目标#%d] mac=%s rssi=%s id=%s alt=%sm" % (
                    t, target_lines, obj.get("mac"), obj.get("rssi"), obj.get("id"), obj.get("alt")))
            # 其他 JSON(状态/校时等)静默, 不刷屏
        elif '"ua_type"' in line or '"op_lat"' in line or '"op_alt"' in line \
                or '"id_type"' in line or '"ut":' in line:
            continue  # 不以 { 开头的 JSON 碎片(中间段/尾段), 静默丢弃
        elif "已暂停" in line:
            print("[%s] [状态] !! 侦测已暂停 !!" % t)
        elif "已恢复" in line:
            print("[%s] [状态] 侦测已恢复" % t)
        elif "手机已连接" in line:
            print("[%s] [BLE] 手机已连接" % t)
        elif "手机已断开" in line:
            print("[%s] [BLE] 手机已断开" % t)
        elif "屏幕初始化" in line or "混杂抓包" in line or "广播已启动" in line or "触控初始化" in line:
            print("[%s] [服务] %s" % (t, line))
        else:
            print("[%s] %s" % (t, line))

        # 断流报警: 超时没有目标数据
        # 注意: 不重置 last_data, 显示"真实累计空闲秒数"(会随等待时间增长);
        #       用 last_warn 做 60 秒去抖, 避免刷屏
        idle = time.time() - last_data
        if idle > timeout_s and target_lines > 0 and time.time() - last_warn >= 60:
            print("[%s] [!!报警!!] 已 %d 秒没有侦测到目标, 检查设备/天线/是否暂停" % (t, int(idle)))
            last_warn = time.time()

except KeyboardInterrupt:
    pass
finally:
    ser.close()

# 统计汇总
dur = time.time() - start
print()
print("=" * 62)
print("  监控结束  |  时长 %d 秒  |  启动日志: %s  |  目标数据: %d 条" % (
    int(dur), "✅ 有" if startup_ok else "❌ 无(检查串口波特率/固件)", target_lines))
print("  平均 %.1f 条目标/分钟" % (target_lines * 60.0 / max(dur, 1)))
print("=" * 62)
