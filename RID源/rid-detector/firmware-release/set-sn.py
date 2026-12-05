# set-sn.py - 通过 USB 串口给 H589 写入设备序列号 (批量刷机流水线用)
# 用法:
#   python set-sn.py COM6 CY2608010001     # 写指定 SN(12位, 末位自动补校验或校验给定)
#   python set-sn.py COM6 -auto 0001       # 自动生成: CY+YYMM+01+流水(3位)+校验
#   python set-sn.py COM6 -check CY2608010001  # 只校验 SN 合法性, 不写入
# 效果: 发送 {"cmd":"setsn","sn":"..."} -> H589 NVS 持久化, 断电不丢
import sys
import time
import datetime

try:
    import serial
except ImportError:
    sys.exit("[ERROR] pyserial 未安装, 请用 PlatformIO 的 python: "
             "C:\\Users\\lee\\.platformio\\penv\\Scripts\\python.exe")

# ===== Luhn mod-34 校验位 (与固件 device_sn.cpp 完全一致) =====
CHARSET = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"   # 34 字符, 无 O/I

def char_val(c):
    if '0' <= c <= '9':
        return ord(c) - ord('0')
    if 'A' <= c <= 'Z':
        v = ord(c) - ord('A') + 10
        if c == 'O' or c == 'I':
            return -1
        if c > 'O':
            v -= 1
        if c > 'I':
            v -= 1
        return v
    return -1

def checksum_char(sn11):
    total = 0
    for i in range(len(sn11) - 1, -1, -1):
        v = char_val(sn11[i])
        if v < 0:
            return '?'
        pos = len(sn11) - 1 - i
        if pos & 1:
            v *= 2
        if v >= 34:
            v -= 34
        total += v
    return CHARSET[(34 - (total % 34)) % 34]

# ===== 出厂默认 SN(首台样机, 用户指定, 无校验位) =====
# 与固件 device_sn.h SN_DEFAULT 一致; 默认值编译进固件, 不经过 setsn 校验
SN_DEFAULT = "CY2608010001"

def sn_valid(sn):
    if sn == SN_DEFAULT:
        return True   # 出厂默认值放行(用户指定首台, 无校验位格式)
    if len(sn) != 12:
        return False
    for ch in sn[:11]:
        if char_val(ch) < 0:
            return False
    return sn[11] == checksum_char(sn[:11])

def auto_sn(seq):
    """自动生成: CY + YYMM + 01(型号) + 流水3位 + 校验位"""
    now = datetime.datetime.now()
    yymm = "%02d%02d" % (now.year % 100, now.month)
    seq3 = "%03d" % (int(seq) % 1000)
    body = "CY" + yymm + "01" + seq3
    return body + checksum_char(body)

def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)

    port = sys.argv[1]
    arg = sys.argv[2]

    # 只校验模式
    if arg == "-check":
        sn = sys.argv[3]
        print("[CHECK] %s -> %s" % (sn, "合法 ✓" if sn_valid(sn) else "非法 ✗"))
        return

    # 自动生成模式
    if arg == "-auto":
        seq = sys.argv[3] if len(sys.argv) > 3 else "001"
        sn = auto_sn(seq)
        print("[AUTO] 生成 SN: %s" % sn)
    else:
        sn = arg.upper()
        if not sn_valid(sn):
            # 容错: 只给 11 位, 自动补校验位
            if len(sn) == 11 and all(char_val(c) >= 0 for c in sn):
                sn = sn + checksum_char(sn)
                print("[FIX] 已补校验位: %s" % sn)
            else:
                sys.exit("[ERROR] SN 非法: %s (需 12 位, 末位为校验位)" % sn)

    cmd = '{"cmd":"setsn","sn":"%s"}\n' % sn
    try:
        ser = serial.Serial(port, 115200, timeout=3)
    except Exception as e:
        sys.exit("[ERROR] 无法打开 %s: %s (检查端口是否被占用)" % (port, e))

    time.sleep(0.3)
    ser.write(cmd.encode())
    time.sleep(0.6)
    # 读回设备回显 (含 t:sn 确认)
    echo = ""
    try:
        echo = ser.read(ser.in_waiting or 200).decode(errors="ignore")
    except Exception:
        pass
    ser.close()

    if "ok" in echo.lower() or "\"t\":\"sn\"" in echo:
        print("[OK] SN 已写入 %s: %s" % (port, sn))
    else:
        print("[WARN] 未收到设备回显, 请检查屏幕是否显示新 SN")
    print("     命令: %s" % cmd.strip())

if __name__ == "__main__":
    main()
