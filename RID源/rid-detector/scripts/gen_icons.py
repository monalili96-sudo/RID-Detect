# 生成小程序地图标记图标 (PNG, 纯标准库)
# drone.png: 红色圆(无人机)  pilot.png: 蓝色圆(飞手)  self.png: 绿色圆(自己)
import struct, zlib, os, math

def make_png(size, draw):
    """draw(x,y)->(r,g,b,a)"""
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            r, g, b, a = draw(x, y)
            row += bytes((r, g, b, a))
        rows.append(bytes(row))
    raw = b''.join(rows)
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
            chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))

def circle(center, radius, color, outline=None):
    cx = cy = center
    def draw(x, y):
        d = math.hypot(x - cx, y - cy)
        if d <= radius - 1.5:
            return color
        if d <= radius:
            return outline if outline else color
        return (0, 0, 0, 0)
    return draw

def icon(size, radius, fill, ring=None):
    return make_png(size, circle(size / 2.0 - 0.5, radius, fill, ring))

out = os.path.join(os.path.dirname(__file__), '..', 'miniprogram', 'images')
os.makedirs(out, exist_ok=True)

# 无人机: 红 #E24B4A + 白描边 (中国股市红涨语义无关, 此处表示告警目标)
open(os.path.join(out, 'drone.png'), 'wb').write(icon(48, 20, (226, 75, 74, 255), (255, 255, 255, 255)))
# 飞手: 蓝 #378ADD
open(os.path.join(out, 'pilot.png'), 'wb').write(icon(40, 16, (55, 138, 221, 255), (255, 255, 255, 255)))
# 自己: 绿 #1D9E75
open(os.path.join(out, 'self.png'), 'wb').write(icon(32, 12, (29, 158, 117, 255), (255, 255, 255, 255)))

print('icons generated ->', out)
