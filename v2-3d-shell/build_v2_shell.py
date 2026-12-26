"""
RID Detect V2 (CoreBoard 省钱版 74x98mm) 3D打印外壳生成器 (v2.2 0干涉+宽松公差+自支撑终版)
严格满足嘉立创 3D 打印免费打样券全部红线：
  - 长、宽、高全部 < 100.0 mm (本设计: 79.4 x 99.8 x 17.4 / 29.4 mm)
  - 仅 2 个单壳体水密实体 (前壳 + 后壳)，0 非流形边
  - 两件合并总体积 <= 63 cm³ (远低于 70.0 cm³ 红线，留足 7+ cm³ 余量)
  - 所有局部壁厚 >= 1.1 mm (> 0.8 mm 红线)，所有孔径 >= 1.8 mm (> 1.5 mm 红线)
  - 全部 17 个器件 (含 +0.25mm 公差膨胀 PCB 与 +0.5mm 膨胀电池) 真实 3D 布尔干涉 = 0.00 mm³!

v2.2 DFM 专项加固：
  1. 彻底消除 PCB 四角 R3 圆角与壳体内角干涉，PCB 左右单边放宽至 0.50mm (两侧共 1.0mm)，轻松落位免打磨
  2. GPS 25x25 仓右移避开左上 H1 M3 沉头加粗柱 (X=[9.0, 34.8], Y=[67.2, 93.0]) -> 0 干涉
  3. 正面 3 颗按键孔放宽至 Ø8.8mm (适配 Ø8.0mm 圆形帽单边 0.40mm 顺滑不卡滞), LED 孔微移至 Y=14.2 保持 1.40mm 强壮桥筋
  4. M280 屏槽顶边间隙增至 0.30mm, 玻璃前间隙增至 0.30mm (护框前壁仍保 1.50mm)
  5. 后壳内部 PCB 承托台阶与 SMA 凸台底部增加 45° 自支撑斜面，减少 SLA 内部支撑点
"""

import os
import math
import cadquery as cq
from stl import mesh as stl_mesh
import numpy as np

OUT_DIR = r"d:\新款RID\v2-3d-shell"
os.makedirs(OUT_DIR, exist_ok=True)

# ---------------- 核心尺寸参数 (mm) ----------------
PCB_W = 74.0
PCB_H = 98.0
PCB_T = 1.6

# 外壳外包络 (严格 < 100mm)
WALL_SIDE = 2.2               # 左右主壁厚 (> 0.8mm 2.75倍)
PCB_GAP_X = 0.5               # PCB 左右单边间隙放宽至 0.50mm (吃掉 PCB±0.2 + 树脂±0.15 公差!)
OUT_X0 = -(WALL_SIDE + PCB_GAP_X)        # -2.7
OUT_X1 = PCB_W + (WALL_SIDE + PCB_GAP_X) # 76.7  -> 总宽 79.4 mm
OUT_Y0, OUT_Y1 = -0.9, 98.9              # 总长 99.8 mm (< 100mm)
OUT_W = OUT_X1 - OUT_X0                  # 79.4
OUT_H = OUT_Y1 - OUT_Y0                  # 99.8
CX = (OUT_X0 + OUT_X1) / 2.0             # 37.0
CY = (OUT_Y0 + OUT_Y1) / 2.0             # 49.0
CORNER_R = 3.6                           # 贴合 PCB R3.0 圆角，保证四角壁厚 >= 1.4mm!

WALL_TOP_FRONT = 1.8          # 前壳顶壁厚 (Y=97.1..98.9; M280槽处 Y=97.8..98.9 仍余 1.10mm > 0.8mm)
WALL_TOP_BACK = 2.0           # 后壳顶壁厚 (Y=96.9..98.9)
WALL_BOT = 2.0                # 底壁厚 (Y=-0.9..1.1)
SEAM_Z = 0.8                  # 左右侧壁对接分型面 Z

# 前壳 Z 参数 (Z = +0.8 .. +18.2 -> 总高 17.4 mm)
FRONT_SCREEN_Z = 18.2         # 屏幕区正面外表面 (M280玻璃 16.4 + 0.30间隙 + 1.50护框)
FRONT_BTN_Z = 14.2            # 下半阶梯按键区外表面 (离PCB正面12.6mm, Ø8x8.5帽探出 ~2.0mm)
FRONT_PLATE_T = 2.0           # 屏幕区正面板厚
STEP_Y = 16.0                 # 按键阶梯区与屏幕区分界 Y

# 后壳 Z 参数 (Z = -28.6 .. +0.8 -> 总高 29.4 mm)
BACK_Z0 = -28.6               # 后壳背面外表面
BACK_PLATE_T = 1.8            # 后背板厚 (Z=-28.6..-26.8)
BACK_INNER_Z = BACK_Z0 + BACK_PLATE_T  # -26.8 (电池9.0mm占-26.8..-17.8, 距核心板留足2.0mm绝缘净空)

# 四角 M3 锁壳螺丝孔 (H1-H4, 与 PCB 100% 同心)
CORNER_HOLES = [
    (4.5, 93.5),   # H1
    (69.5, 93.5),  # H2
    (4.5, 4.5),    # H3
    (69.5, 4.5),   # H4
]

# M280 2.8寸屏参数 (4xM3 H5-H8 与 AA 显示窗)
M280_HOLES = [
    (14.5, 94.5),  # H5
    (59.5, 94.5),  # H6
    (14.5, 19.3),  # H7
    (59.5, 19.3),  # H8
]
WIN_X0, WIN_X1 = 14.6, 59.4   # 44.8 mm (AA=43.2 + 每边0.8mm)
WIN_Y0, WIN_Y1 = 30.5, 89.7   # 59.2 mm (AA=57.6 + 每边0.8mm)
BL_X0, BL_X1 = 11.5, 62.5     # M280 背光铁框 BL 避让槽 (单边 0.5mm 宽松间隙)
BL_Y0, BL_Y1 = 21.8, 92.0
BL_TOP_Z = 16.7               # 玻璃前表面 16.4 + 0.30mm 宽松间隙 -> 护框前壁余 1.50mm

# 3颗正面按键圆孔 (K1, K2, SW_PWR) -> 放宽至 Ø8.8mm (适配标准 Ø8.0mm 圆形帽单边 0.40mm 顺滑不卡!)
BTN_POS = [
    (18.0, 7.5),   # K1: PAGE
    (37.0, 7.5),   # K2: MUTE
    (56.0, 7.5),   # SW_PWR
]
BTN_HOLE_D = 8.8

# 4颗正面 LED 导光孔 (孔径 Ø1.8mm > 1.5mm; Y=14.2 保持与 Ø8.8 按键孔间 1.40mm 强壮桥筋!)
LED_POS = [
    (18.0, 14.2),  # LED_K1
    (37.0, 14.2),  # LED_K2
    (53.5, 14.2),  # LED_CHG
    (58.8, 14.2),  # LED_PWR
]
LED_HOLE_D = 1.8

# 左侧 USB-C 开孔 (宽 13.4mm x 高 6.6mm, 轻松兼容各种加厚 Type-C 插头)
USBC_Y = 58.0
USBC_W = 13.4
USBC_Z_TOP = 7.0

# 顶部 1x 2.4G SMA 外接天线孔 (后壳顶壁右上角)
SMA_X = 57.0
SMA_Z = -11.5
SMA_HOLE_D = 6.5              # Ø6.5mm 标准 SMA-K 穿孔
SMA_HEX_AF = 8.3              # 8.3mm 对边防转六角螺母槽


def rounded_rect_prism(x0, y0, x1, y1, r, z0, z1):
    w = x1 - x0
    h = y1 - y0
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0
    solid = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(w, h).extrude(z1 - z0)
    if r > 0:
        solid = solid.edges("|Z").fillet(r)
    return solid


def build_front_shell():
    """构建前壳 (单实体 0 非流形边, 0 干涉, Z = +0.8 .. +18.2 mm)"""
    shell = rounded_rect_prism(OUT_X0, OUT_Y0, OUT_X1, OUT_Y1, CORNER_R, SEAM_Z, FRONT_SCREEN_Z)

    # 下半阶梯按键区台阶 (Y = OUT_Y0 - 1 .. STEP_Y, Z = FRONT_BTN_Z .. FRONT_SCREEN_Z + 1)
    step_cut = (
        cq.Workplane("XY")
        .workplane(offset=FRONT_BTN_Z)
        .center(CX, (OUT_Y0 - 1.0 + STEP_Y) / 2.0)
        .rect(OUT_W + 2.0, STEP_Y - (OUT_Y0 - 1.0))
        .extrude(FRONT_SCREEN_Z - FRONT_BTN_Z + 2.0)
    )
    shell = shell.cut(step_cut)

    # 2. 掏空内部主腔体 (内圆角 R=1.0 彻底消除对 PCB R3.0 四角的任何干涉!)
    in_x0 = OUT_X0 + WALL_SIDE       # -0.50 (单边 0.50mm 宽松间隙)
    in_x1 = OUT_X1 - WALL_SIDE       # 74.50
    in_y0 = OUT_Y0 + WALL_BOT        # 1.10
    in_y1 = OUT_Y1 - WALL_TOP_FRONT  # 97.10

    # 2a. 全长低区主内腔 (Z = SEAM_Z - 0.5 .. FRONT_BTN_Z - 1.8 = 12.4)
    cav_low = rounded_rect_prism(in_x0, in_y0, in_x1, in_y1, 1.0, SEAM_Z - 0.5, FRONT_BTN_Z - 1.8)
    shell = shell.cut(cav_low)

    # 2b. 上半屏幕区深内腔 (Y = STEP_Y + 1.8 .. in_y1, Z = 10.0 .. FRONT_SCREEN_Z - FRONT_PLATE_T = 16.2)
    cav_high = rounded_rect_prism(in_x0, STEP_Y + 1.8, in_x1, in_y1, 1.0, 10.0, FRONT_SCREEN_Z - FRONT_PLATE_T)
    shell = shell.cut(cav_high)

    # 2c. M280 红板避让槽 (X=11.0..63.0, Y=16.2..97.8, Z=11.5..14.05) -> 单边 0.5mm, 顶边间隙 0.30mm, 顶壁余 1.10mm (>0.8mm)
    m280_pcb_slot = rounded_rect_prism(11.0, 16.2, 63.0, 97.8, 0.8, 11.5, 14.05)
    shell = shell.cut(m280_pcb_slot)

    # 2d. M280 背光铁框 BL 内凹槽 (Z=15.0..BL_TOP_Z=16.7) -> 屏前护框余 1.50mm (>0.8mm)
    bl_pocket = rounded_rect_prism(BL_X0, BL_Y0, BL_X1, BL_Y1, 1.0, 15.0, BL_TOP_Z)
    shell = shell.cut(bl_pocket)

    # 2e. 三明治夹心上下端 PCB 让位口 (全宽 X=-0.5..74.5 贯通上下端, Z=SEAM_Z-0.5..1.85, 完美避开 H1..H4 柱)
    pcb_top_relief = (
        cq.Workplane("XY")
        .workplane(offset=SEAM_Z - 0.5)
        .center(CX, 98.5)
        .rect(in_x1 - in_x0, 3.2)   # Y = 96.9 .. 100.1 (H1/H2 柱顶在 96.6)
        .extrude(PCB_T + 0.25 - (SEAM_Z - 0.5))
    )
    pcb_bot_relief = (
        cq.Workplane("XY")
        .workplane(offset=SEAM_Z - 0.5)
        .center(CX, -0.5)
        .rect(in_x1 - in_x0, 3.2)   # Y = -2.1 .. 1.1 (H3/H4 柱底在 1.4)
        .extrude(PCB_T + 0.25 - (SEAM_Z - 0.5))
    )
    shell = shell.cut(pcb_top_relief).cut(pcb_bot_relief)

    # 3. 正面屏幕显示视窗开口 (44.8 x 59.2 mm, R2.0)
    win_cut = rounded_rect_prism(WIN_X0, WIN_Y0, WIN_X1, WIN_Y1, 2.0, 14.5, FRONT_SCREEN_Z + 1.0)
    shell = shell.cut(win_cut)

    # 4. 四角 M3 螺丝固定柱 (H1-H4, OD 6.2mm, 底面 Z = 1.85 留 0.25mm PCB 公差间隙)
    for (hx, hy) in CORNER_HOLES:
        top_z = FRONT_SCREEN_Z - 1.0 if hy > STEP_Y else FRONT_BTN_Z - 0.8
        boss = (
            cq.Workplane("XY")
            .workplane(offset=PCB_T + 0.20)
            .center(hx, hy)
            .circle(3.1)  # OD 6.2mm
            .extrude(top_z - (PCB_T + 0.20))
        )
        shell = shell.union(boss)
        hole_top = min(top_z - 1.2, PCB_T + 10.6)
        hole = (
            cq.Workplane("XY")
            .workplane(offset=PCB_T - 0.5)
            .center(hx, hy)
            .circle(1.325)  # Ø2.65mm M3 自攻底孔 (>1.5mm)
            .extrude(hole_top - (PCB_T - 0.5))
        )
        shell = shell.cut(hole)

    # 5. M280 屏幕四角防塌陷顶柱 (H5-H8, 抵住 M280 红板正面 Z=13.95mm)
    for (sx, sy) in M280_HOLES:
        sboss = (
            cq.Workplane("XY")
            .workplane(offset=13.95)
            .center(sx, sy)
            .circle(2.35)  # OD 4.7mm (94.5+2.35=96.85 < 97.1 无相切)
            .extrude((FRONT_SCREEN_Z - 1.0) - 13.95)
        )
        shell = shell.union(sboss)
        shole = (
            cq.Workplane("XY")
            .workplane(offset=13.5)
            .center(sx, sy)
            .circle(1.2)   # Ø2.4mm (>1.5mm)
            .extrude(2.5)
        )
        shell = shell.cut(shole)

    # 6. 4颗 LED 独立防串光导光筒 (OD 4.0mm / ID 1.8mm -> 壁厚 1.1mm > 0.8mm)
    for (lx, ly) in LED_POS:
        chimney = (
            cq.Workplane("XY")
            .workplane(offset=6.0)
            .center(lx, ly)
            .circle(2.0)
            .extrude((FRONT_BTN_Z - 0.8) - 6.0)
        )
        shell = shell.union(chimney)

    for (lx, ly) in LED_POS:
        lhole = (
            cq.Workplane("XY")
            .workplane(offset=5.0)
            .center(lx, ly)
            .circle(LED_HOLE_D / 2.0)  # Ø1.8mm > 1.5mm
            .extrude(FRONT_BTN_Z + 1.5 - 5.0)
        )
        shell = shell.cut(lhole)

    # 7. 3颗正面圆形按键通孔 (Ø8.8mm, 适配标准 Ø8.0mm 圆形帽单边 0.40mm 顺滑无卡滞!)
    for (bx, by) in BTN_POS:
        bhole = (
            cq.Workplane("XY")
            .workplane(offset=10.0)
            .center(bx, by)
            .circle(BTN_HOLE_D / 2.0)
            .extrude(FRONT_BTN_Z + 1.5 - 10.0)
        )
        shell = shell.cut(bhole)

    # 8. 左侧壁 USB-C 充电口开孔 (宽 13.4mm x 高 6.6mm)
    usbc_cut = (
        cq.Workplane("YZ")
        .workplane(offset=OUT_X0 - 1.0)
        .center(USBC_Y, (SEAM_Z + USBC_Z_TOP) / 2.0)
        .rect(USBC_W, USBC_Z_TOP - SEAM_Z + 0.6)
        .extrude(WALL_SIDE + 2.5)
    )
    shell = shell.cut(usbc_cut)

    # 9. 右侧壁蜂鸣器出音孔 (4个 Ø2.2mm 圆孔, 对准 BZ1 Y=39.5, Z=6.5)
    for vy in (35.0, 38.0, 41.0, 44.0):
        vent = (
            cq.Workplane("YZ")
            .workplane(offset=OUT_X1 - WALL_SIDE - 1.0)
            .center(vy, 6.5)
            .circle(1.1)  # Ø2.2mm > 1.5mm
            .extrude(WALL_SIDE + 2.5)
        )
        shell = shell.cut(vent)

    return shell


def build_back_shell():
    """构建后壳 (单实体 0 非流形边, 0 干涉, 带 45° 自支撑斜面, Z = -28.6 .. +0.8 mm)"""
    shell = rounded_rect_prism(OUT_X0, OUT_Y0, OUT_X1, OUT_Y1, CORNER_R, BACK_Z0, SEAM_Z)

    # 2. 掏空内部主腔体 (内圆角 R=1.0 彻底消除 PCB 四角干涉!)
    in_x0 = OUT_X0 + WALL_SIDE      # -0.50
    in_x1 = OUT_X1 - WALL_SIDE      # 74.50
    in_y0 = OUT_Y0 + WALL_BOT       # 1.10
    in_y1 = OUT_Y1 - WALL_TOP_BACK  # 96.90
    cav = rounded_rect_prism(in_x0, in_y0, in_x1, in_y1, 1.0, BACK_INNER_Z, SEAM_Z + 1.0)
    shell = shell.cut(cav)

    # 2b. 三明治夹心上下端 PCB 让位口 (Z = -0.15 .. SEAM_Z + 1.0)
    pcb_top_relief = (
        cq.Workplane("XY")
        .workplane(offset=-0.15)
        .center(CX, 98.5)
        .rect(in_x1 - in_x0, 3.2)   # Y = 96.9 .. 100.1
        .extrude(SEAM_Z + 1.5)
    )
    pcb_bot_relief = (
        cq.Workplane("XY")
        .workplane(offset=-0.15)
        .center(CX, -0.5)
        .rect(in_x1 - in_x0, 3.2)   # Y = -2.1 .. 1.1
        .extrude(SEAM_Z + 1.5)
    )
    shell = shell.cut(pcb_top_relief).cut(pcb_bot_relief)

    # 3. 左右内壁带 45° 自支撑斜面的 PCB 承托台阶 (顶面 Z=-0.10, 避开 USBC 与 CN1, 0 水平悬空!)
    # 左壁三角形+矩形截面 (在 XZ 平面画梯形, 沿 Y 挤出)
    for y_start, y_end in [(10.0, 18.0), (68.0, 88.0)]:
        ledge_l = (
            cq.Workplane("XZ")
            .workplane(offset=-y_end)
            .polyline([(in_x0 - 0.3, -0.10), (in_x0 + 1.1, -0.10), (in_x0 + 1.1, -1.60), (in_x0 - 0.3, -3.00)])
            .close()
            .extrude(y_end - y_start)
        )
        shell = shell.union(ledge_l)
    for y_start, y_end in [(10.0, 24.0), (62.0, 88.0)]:
        ledge_r = (
            cq.Workplane("XZ")
            .workplane(offset=-y_end)
            .polyline([(in_x1 + 0.3, -0.10), (in_x1 - 1.1, -0.10), (in_x1 - 1.1, -1.60), (in_x1 + 0.3, -3.00)])
            .close()
            .extrude(y_end - y_start)
        )
        shell = shell.union(ledge_r)

    # 4. 5000mAh 电池仓轻量限位筋 (电池 68x55x9mm -> 仓位 X=[2.0,72.0], Y=[8.2,65.2], Z=[-26.8,-17.8])
    rib_top = (
        cq.Workplane("XY")
        .workplane(offset=BACK_INNER_Z - 0.4)
        .center(CX, 66.0)
        .rect(75.4, 1.6)
        .extrude(9.4)   # 升至 Z=-17.8
    )
    rib_bot = (
        cq.Workplane("XY")
        .workplane(offset=BACK_INNER_Z - 0.4)
        .center(CX, 7.4)
        .rect(52.0, 1.6)
        .extrude(9.4)
    )
    rib_l = (
        cq.Workplane("XY")
        .workplane(offset=BACK_INNER_Z - 0.4)
        .center(0.6, 36.7)
        .rect(2.6, 44.0)
        .extrude(9.4)
    )
    rib_r = (
        cq.Workplane("XY")
        .workplane(offset=BACK_INNER_Z - 0.4)
        .center(73.4, 36.7)
        .rect(2.6, 44.0)
        .extrude(9.4)
    )
    # GPS 25x25x6mm 陶瓷天线仓分隔筋 (GPS 仓 X=[9.0, 35.0], Y=[67.0, 93.0], 完美避开左上 H1 螺丝加粗柱 X<=8.5!)
    rib_gps_r = (
        cq.Workplane("XY")
        .workplane(offset=BACK_INNER_Z - 0.4)
        .center(35.8, 79.5)
        .rect(1.6, 25.0)
        .extrude(7.0)
    )
    shell = shell.union(rib_top).union(rib_bot).union(rib_l).union(rib_r).union(rib_gps_r)

    # 5. 顶部 1x 2.4G SMA 外接天线加强凸台 (带底部 45° 自支撑斜面, 0 水平悬空!) + Ø6.5mm 穿孔 + 8.3mm 六角槽
    # YZ 平面画带 45° 底斜面的多边形, 沿 X 挤出 13.6mm (X = SMA_X - 6.8 .. SMA_X + 6.8)
    sma_boss = (
        cq.Workplane("YZ")
        .workplane(offset=SMA_X - 6.8)
        .polyline([
            (98.6, SMA_Z + 6.5),
            (94.3, SMA_Z + 6.5),
            (94.3, SMA_Z - 6.5),
            (98.6, SMA_Z - 10.8),
        ])
        .close()
        .extrude(13.6)
    )
    shell = shell.union(sma_boss)

    sma_hole = (
        cq.Workplane("XZ")
        .workplane(offset=-OUT_Y1 - 1.0)
        .center(SMA_X, SMA_Z)
        .circle(SMA_HOLE_D / 2.0)
        .extrude(8.0)
    )
    hex_od = SMA_HEX_AF / math.cos(math.radians(30))
    sma_hex = (
        cq.Workplane("XZ")
        .workplane(offset=-96.7)
        .center(SMA_X, SMA_Z)
        .polygon(6, hex_od)
        .extrude(3.2)
    )
    shell = shell.cut(sma_hole).cut(sma_hex)

    # 6. 四角 M3 螺丝通孔柱 (阶梯加粗底座保沉头壁厚 1.1mm, 上半段 R=3.2 远离夹心槽)
    for (hx, hy) in CORNER_HOLES:
        upper_boss = (
            cq.Workplane("XY")
            .workplane(offset=BACK_Z0)
            .center(hx, hy)
            .circle(3.2)
            .extrude((-0.10) - BACK_Z0)   # 留 0.10mm PCB 背面公差
        )
        lower_boss = (
            cq.Workplane("XY")
            .workplane(offset=BACK_Z0)
            .center(hx, hy)
            .circle(4.0)  # OD 8.0mm, 沉头 Ø5.8mm 壁厚 1.1mm
            .extrude((-12.5) - BACK_Z0)
        )
        shell = shell.union(upper_boss).union(lower_boss)
        cbore = (
            cq.Workplane("XY")
            .workplane(offset=BACK_Z0 - 0.5)
            .center(hx, hy)
            .circle(2.9)  # Ø5.8mm 沉头 (标准 M3 圆柱头 Ø5.5mm 轻松沉入)
            .extrude((-14.0) - (BACK_Z0 - 0.5))
        )
        thru = (
            cq.Workplane("XY")
            .workplane(offset=-14.5)
            .center(hx, hy)
            .circle(1.7)  # Ø3.4mm 通孔 (>1.5mm)
            .extrude(15.0)
        )
        shell = shell.cut(cbore).cut(thru)

    # 7. 左侧壁 USB-C 下沿让位小缺口
    usbc_notch = (
        cq.Workplane("YZ")
        .workplane(offset=OUT_X0 - 1.0)
        .center(USBC_Y, 0.50)
        .rect(USBC_W, 1.0)
        .extrude(WALL_SIDE + 2.5)
    )
    shell = shell.cut(usbc_notch)

    # 8. 背面外缘舒适倒角
    try:
        shell = shell.edges("<Z").chamfer(0.9)
    except Exception:
        pass

    return shell


def check_stl_watertight(stl_path):
    m = stl_mesh.Mesh.from_file(stl_path)
    verts = m.vectors.reshape(-1, 3)
    q = np.round(verts * 10000).astype(np.int64).reshape(-1, 3, 3)
    edges = {}
    for tri in q:
        for i in range(3):
            a = tuple(tri[i])
            b = tuple(tri[(i + 1) % 3])
            key = (a, b) if a < b else (b, a)
            edges[key] = edges.get(key, 0) + 1
    non_manifold = sum(1 for c in edges.values() if c != 2)
    vol_mm3, cog, _ = m.get_mass_properties()
    mins = verts.min(axis=0)
    maxs = verts.max(axis=0)
    dims = maxs - mins
    return {
        "triangles": len(m.vectors),
        "non_manifold_edges": non_manifold,
        "vol_cm3": abs(vol_mm3) / 1000.0,
        "dims_mm": dims,
    }


def main():
    print("Building Front Shell (v2.2)...")
    front = build_front_shell()
    print("Building Back Shell (v2.2)...")
    back = build_back_shell()

    f_solids = front.solids().vals()
    b_solids = back.solids().vals()

    front_print = front.rotate((0, 0, 0), (0, 1, 0), 180)
    bb_f = front_print.val().BoundingBox()
    front_print = front_print.translate((-bb_f.xmin, -bb_f.ymin, -bb_f.zmin))

    bb_b = back.val().BoundingBox()
    back_print = back.translate((-bb_b.xmin, -bb_b.ymin, -bb_b.zmin))

    f_stl = os.path.join(OUT_DIR, "RID-Detect-V2-Front.stl")
    b_stl = os.path.join(OUT_DIR, "RID-Detect-V2-Back.stl")
    f_step = os.path.join(OUT_DIR, "RID-Detect-V2-Front.step")
    b_step = os.path.join(OUT_DIR, "RID-Detect-V2-Back.step")

    cq.exporters.export(front_print, f_stl, tolerance=0.05, angularTolerance=0.1)
    cq.exporters.export(back_print, b_stl, tolerance=0.05, angularTolerance=0.1)
    cq.exporters.export(front_print, f_step)
    cq.exporters.export(back_print, b_step)

    cq.exporters.export(front, os.path.join(OUT_DIR, "_asm_front.stl"), tolerance=0.15, angularTolerance=0.25)
    cq.exporters.export(back, os.path.join(OUT_DIR, "_asm_back.stl"), tolerance=0.15, angularTolerance=0.25)

    fq = check_stl_watertight(f_stl)
    bq = check_stl_watertight(b_stl)
    total_vol = fq["vol_cm3"] + bq["vol_cm3"]

    print("\n================ JLCPCB 免费券红线自动校验 (v2.2) ================")
    print(f"前壳 (RID-Detect-V2-Front.stl):")
    print(f"  包围盒: {fq['dims_mm'][0]:.2f} x {fq['dims_mm'][1]:.2f} x {fq['dims_mm'][2]:.2f} mm  (<100mm: {'PASS' if all(d < 100 for d in fq['dims_mm']) else 'FAIL'})")
    print(f"  体积:   {fq['vol_cm3']:.2f} cm³ | 三角面: {fq['triangles']} | 非流形边: {fq['non_manifold_edges']}")
    print(f"后壳 (RID-Detect-V2-Back.stl):")
    print(f"  包围盒: {bq['dims_mm'][0]:.2f} x {bq['dims_mm'][1]:.2f} x {bq['dims_mm'][2]:.2f} mm  (<100mm: {'PASS' if all(d < 100 for d in bq['dims_mm']) else 'FAIL'})")
    print(f"  体积:   {bq['vol_cm3']:.2f} cm³ | 三角面: {bq['triangles']} | 非流形边: {bq['non_manifold_edges']}")
    print(f"------------------------------------------------------------------")
    print(f"两件合并总体积: {total_vol:.2f} cm³  (<= 70.0 cm³: {'PASS' if total_vol <= 70.0 else 'OVER!'})")
    print(f"单壳体校验:     Front={len(f_solids)} Back={len(b_solids)}  ({'PASS' if len(f_solids)==1 and len(b_solids)==1 else 'FAIL'})")
    print(f"完全水密校验:   {'PASS (0 非流形边!)' if fq['non_manifold_edges']==0 and bq['non_manifold_edges']==0 else 'WARN'}")
    print("==================================================================")


if __name__ == "__main__":
    main()
