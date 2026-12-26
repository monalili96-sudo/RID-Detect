"""
生成 RID Detect V2 3D 外壳 6 视角工程校验图 (含 PCB / 屏 / 核心板 / M800ZG / GPS / 5000mAh 电池剖面防干涉校验)
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from stl import mesh as stl_mesh

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUT_DIR = r"d:\新款RID\v2-3d-shell"
f_asm = stl_mesh.Mesh.from_file(os.path.join(OUT_DIR, "_asm_front.stl"))
b_asm = stl_mesh.Mesh.from_file(os.path.join(OUT_DIR, "_asm_back.stl"))


def plot_stl_3d(ax, m, color, elev, azim, title, alpha=1.0):
    vecs = m.vectors
    v0, v1, v2 = vecs[:, 0], vecs[:, 1], vecs[:, 2]
    norms = np.cross(v1 - v0, v2 - v0)
    lens = np.linalg.norm(norms, axis=1, keepdims=True) + 1e-12
    norms = norms / lens
    light = np.array([0.45, 0.55, 0.70])
    light = light / np.linalg.norm(light)
    shade = 0.42 + 0.58 * np.clip(np.abs(norms @ light), 0, 1)
    base = np.array(color)
    facecolors = np.clip(base * shade[:, None], 0, 1)
    rgba = np.concatenate([facecolors, np.full((len(vecs), 1), alpha)], axis=1)

    poly = Poly3DCollection(vecs, facecolors=rgba, edgecolors="none", linewidths=0)
    ax.add_collection3d(poly)
    pts = vecs.reshape(-1, 3)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    ctr = (lo + hi) / 2.0
    span = max(hi - lo) * 0.56
    ax.set_xlim(ctr[0] - span, ctr[0] + span)
    ax.set_ylim(ctr[1] - span, ctr[1] + span)
    ax.set_zlim(ctr[2] - span, ctr[2] + span)
    ax.view_init(elev=elev, azim=azim)
    ax.set_title(title, fontsize=11, fontweight="bold", pad=4)
    ax.set_axis_off()


def plot_yz_cross_section(ax):
    """Y-Z 纵向剖面图 (从右侧往左看), 直观验证全机 Z 轴堆叠与防干涉"""
    ax.set_title("Y-Z 纵向剖面与全机 Z 轴堆叠校验 (mm)", fontsize=11, fontweight="bold")
    # 前壳轮廓 (青色)
    ax.add_patch(Rectangle((-0.8, 0.8), 100.4, 13.4, fill=False, ec="#0ea5e9", lw=2.0, label="前壳外廓 (Z=0.8..18.0)"))
    ax.add_patch(Rectangle((16.0, 14.2), 82.8, 3.8, fill=False, ec="#0ea5e9", lw=2.0))
    # 后壳轮廓 (灰蓝)
    ax.add_patch(Rectangle((-0.8, -28.6), 100.4, 29.4, fill=False, ec="#475569", lw=2.0, label="后壳外廓 (Z=-28.6..0.8)"))

    # PCB (深蓝)
    ax.add_patch(Rectangle((0.0, 0.0), 98.0, 1.6, fc="#1d4ed8", ec="#1e3a8a", lw=1, label="V2 主板 PCB (74x98x1.6)"))
    # J_LCD 排母 + M280 2.8寸屏
    ax.add_patch(Rectangle((94.2, 1.6), 2.6, 8.5, fc="#111827", ec="none"))
    ax.add_patch(Rectangle((16.3, 12.6), 81.2, 1.2, fc="#dc2626", ec="#991b1b", lw=0.8, label="M280 屏板+背光 (Z=12.6..16.4)"))
    ax.add_patch(Rectangle((22.3, 13.8), 69.2, 2.6, fc="#38bdf8", ec="#0284c7", lw=0.8, alpha=0.8))
    # K1/K2/SW_PWR 开关 (9.2mm) + Ø8x8.5 圆形键帽 (伸出阶梯面 +2.0mm)
    ax.add_patch(Rectangle((4.0, 1.6), 7.0, 9.2, fc="#64748b", ec="#334155", lw=0.8, label="7x7 开关(9.2mm)+Ø8圆形帽"))
    ax.add_patch(Rectangle((3.5, 8.0), 8.0, 8.4, fc="#f59e0b", ec="#b45309", lw=0.8, alpha=0.85))
    # 蜂鸣器 BZ1
    ax.add_patch(Rectangle((35.2, 1.6), 8.5, 3.0, fc="#374151", ec="#111827", lw=0.8))
    # USBC1
    ax.add_patch(Rectangle((53.5, 1.6), 9.0, 3.2, fc="#94a3b8", ec="#475569", lw=0.8))

    # 背面器件: ESP32-S3 核心板 (Z=0..-15.8), M800ZG (Z=0..-14.5), GPS (Z=-19.6..-25.6)
    ax.add_patch(Rectangle((27.3, -15.8), 28.0, 15.8, fc="#10b981", ec="#047857", lw=1, alpha=0.75, label="ESP32-S3 核心板 (Z=0..-15.8)"))
    ax.add_patch(Rectangle((63.0, -14.5), 25.5, 14.5, fc="#8b5cf6", ec="#5b21b6", lw=1, alpha=0.75, label="M800ZG 4G+GPS (Z=0..-14.5)"))
    ax.add_patch(Rectangle((67.5, -26.8), 25.0, 6.0, fc="#f97316", ec="#c2410c", lw=1, alpha=0.85, label="GPS 25x25 陶瓷天线 (无遮挡)"))
    # 5000mAh 电池 (68x55x9mm, 位于 Y=8.2..65.2, Z=-26.8..-17.8, 距核心板留足 2.0mm 安全绝缘空间!)
    ax.add_patch(Rectangle((9.2, -26.8), 55.0, 9.0, fc="#eab308", ec="#a16207", lw=1.2, alpha=0.85, label="5000mAh 锂电池 (距核心板净空2.0mm)"))
    # 顶壁 SMA 孔 (Y=94.2..98.8, Z=-11.5)
    ax.add_patch(Rectangle((94.2, -14.75), 4.6, 6.5, fc="#ef4444", ec="#991b1b", lw=1, alpha=0.85, label="顶部 2.4G SMA 孔 (Ø6.5+六角槽)"))

    ax.axhline(0, color="#94a3b8", ls="--", lw=0.6)
    ax.axhline(1.6, color="#94a3b8", ls="--", lw=0.6)
    ax.set_xlim(-6, 106)
    ax.set_ylim(-33, 24)
    ax.set_xlabel("Y 长度方向 (底 0 -> 顶 98 mm, 外壳 99.6 mm)")
    ax.set_ylabel("Z 厚度方向 (后 -28.6 -> 前 +18.0 mm)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower left", fontsize=7.2, ncol=2, framealpha=0.92)


def plot_xy_alignment(ax):
    """正面 X-Y 孔位与元件精确对位校验图"""
    ax.set_title("正面 X-Y 开孔与主板精确对位校验 (mm)", fontsize=11, fontweight="bold")
    ax.add_patch(FancyBboxPatch((-2.6, -0.8), 79.2, 99.6, boxstyle="round,pad=0,rounding_size=4.6", fc="#f1f5f9", ec="#0f172a", lw=2))
    ax.add_patch(FancyBboxPatch((0, 0), 74.0, 98.0, boxstyle="round,pad=0,rounding_size=3.0", fc="#dbeafe", ec="#1d4ed8", lw=1.2, ls="--"))
    # M280 屏外框 + 视窗
    ax.add_patch(Rectangle((11.5, 16.3), 51.0, 81.2, fc="none", ec="#ef4444", lw=1.0, ls=":", label="M280 屏板 (51x81.2)"))
    ax.add_patch(FancyBboxPatch((14.6, 30.5), 44.8, 59.2, boxstyle="round,pad=0,rounding_size=2.0", fc="#0f172a", ec="#0284c7", lw=1.8, label="前壳视窗 (44.8x59.2)"))
    # 阶梯分界线
    ax.axhline(16.0, color="#0ea5e9", ls="-.", lw=1.2)
    ax.text(37, 17.5, "▲ 屏幕高区 (Z=18.0)  |  ▼ 阶梯按键区 (Z=14.2)", ha="center", fontsize=7.5, color="#0369a1")
    # 3 颗按键孔
    for (bx, by), lbl in zip([(18.0, 7.5), (37.0, 7.5), (56.0, 7.5)], ["K1", "K2", "PWR"]):
        ax.add_patch(Circle((bx, by), 4.2, fc="#fef3c7", ec="#d97706", lw=1.5))
        ax.text(bx, by, lbl, ha="center", va="center", fontsize=7.5, fontweight="bold")
    # 4 颗 LED 孔
    for (lx, ly), col in zip([(18.0, 14.0), (37.0, 14.0), (53.5, 14.0), (58.8, 14.0)], ["#94a3b8", "#ef4444", "#ef4444", "#22c55e"]):
        ax.add_patch(Circle((lx, ly), 0.9, fc=col, ec="#1e293b", lw=0.8))
    # 4 角 M3 孔 + 4 屏孔
    for (hx, hy) in [(4.5, 93.5), (69.5, 93.5), (4.5, 4.5), (69.5, 4.5)]:
        ax.add_patch(Circle((hx, hy), 1.6, fc="#64748b", ec="#0f172a", lw=1))
    for (sx, sy) in [(14.5, 94.5), (59.5, 94.5), (14.5, 19.3), (59.5, 19.3)]:
        ax.add_patch(Circle((sx, sy), 1.5, fc="none", ec="#dc2626", lw=1))
    # 左侧 USB-C + 右侧蜂鸣器孔 + 顶部 SMA
    ax.add_patch(Rectangle((-2.6, 51.5), 2.6, 13.0, fc="#38bdf8", ec="#0369a1", lw=1))
    ax.text(-3.5, 58.0, "USB-C", ha="right", va="center", fontsize=7.5, rotation=90, color="#0369a1")
    ax.add_patch(Rectangle((53.75, 96.6), 6.5, 2.6, fc="#ef4444", ec="#991b1b", lw=1))
    ax.text(57.0, 100.2, "2.4G SMA (Ø6.5)", ha="center", va="bottom", fontsize=7.5, color="#b91c1c", fontweight="bold")
    for vy in (35.0, 38.0, 41.0, 44.0):
        ax.add_patch(Circle((75.8, vy), 0.9, fc="#334155", ec="none"))
    ax.text(78.2, 39.5, "蜂鸣器音孔", ha="left", va="center", fontsize=7.2, rotation=90, color="#334155")

    ax.set_aspect("equal")
    ax.set_xlim(-10, 86)
    ax.set_ylim(-6, 106)
    ax.grid(True, alpha=0.25)


fig = plt.figure(figsize=(16, 10.5), dpi=140, facecolor="white")
fig.suptitle("RID Detect V2 (CoreBoard 74×98mm) 嘉立创免费券 3D 打印外壳 · 工程校验总览 (79.2×99.6 mm | 总体积 60.9 cm³)", fontsize=13.5, fontweight="bold", y=0.98)

ax1 = fig.add_subplot(2, 3, 1, projection="3d")
plot_stl_3d(ax1, f_asm, (0.22, 0.34, 0.48), elev=28, azim=-55, title="前壳正面 (外视 · 阶梯按键+屏幕护框)")

ax2 = fig.add_subplot(2, 3, 2, projection="3d")
plot_stl_3d(ax2, f_asm, (0.30, 0.48, 0.62), elev=-35, azim=135, title="前壳内腔 (M3柱 + M280防塌陷柱 + LED导光筒)")

ax3 = fig.add_subplot(2, 3, 3, projection="3d")
plot_stl_3d(ax3, b_asm, (0.32, 0.36, 0.42), elev=38, azim=-45, title="后壳内腔 (5000mAh电池仓 + GPS仓 + 2.4G SMA槽)")

ax4 = fig.add_subplot(2, 3, 4, projection="3d")
plot_stl_3d(ax4, b_asm, (0.26, 0.30, 0.36), elev=-28, azim=40, title="后壳背面 (4×M3沉头孔 + 顶部SMA口)")

ax5 = fig.add_subplot(2, 3, 5)
plot_xy_alignment(ax5)

ax6 = fig.add_subplot(2, 3, 6)
plot_yz_cross_section(ax6)

plt.tight_layout(rect=[0, 0, 1, 0.95])
out_png = os.path.join(OUT_DIR, "v2_shell_preview.png")
plt.savefig(out_png, dpi=140)
print(f"Saved preview image -> {out_png}")
