"""画 back-mod.stl 的 3D 示意图(底部视角), 标注 4 个开口位置"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from matplotlib import font_manager
# Windows 中文字体
for fp in [r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\msyh.ttf', r'C:\Windows\Fonts\simhei.ttf']:
    try:
        font_manager.fontManager.addfont(fp)
        break
    except Exception:
        continue
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

m = trimesh.load('back-mod.stl')
outlines = m.outline()

# 收集 >10 点的开口
opens = []
for i, e in enumerate(outlines.entities):
    if len(e.points) < 10:
        continue
    pts = m.vertices[e.points]
    opens.append({
        'id': i + 1,
        'center': pts.mean(axis=0),
        'size': pts.max(axis=0) - pts.min(axis=0),
        'n': len(e.points)
    })

fig = plt.figure(figsize=(10, 8))
ax = fig.add_subplot(111, projection='3d')

# 显示模型线框(降采样控制密度)
v = m.vertices
f = m.faces
step = max(1, len(f) // 4000)   # 最多画 ~4000 个三角面
for i in range(0, len(f), step):
    tri = v[f[i]]
    ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
            [tri[0,1], tri[1,1], tri[2,1], tri[0,1]],
            [tri[0,2], tri[1,2], tri[2,2], tri[0,2]],
            color='0.55', lw=0.3, alpha=0.5)

# 标注开口
colors = ['#FF0000', '#0000FF', '#00AA00', '#FF8800']
labels = ['红框候选#1 (9.5x17.1x1.8)', '蓝框候选#2 (0.5x17.1x1.6)', '红框候选#3 (0.5x1.7x0.3)', '#4 (0.6x6.2x0.3)']
for idx, o in enumerate(opens):
    c = o['center']
    ax.scatter([c[0]], [c[1]], [c[2]], color=colors[idx], s=120, marker='o', depthshade=False)
    ax.text(c[0], c[1], c[2] + 1.5, labels[idx], color=colors[idx], fontsize=9, ha='center')

# 底部视角(仰视): elev=90 从 +Z 看底面 -> 用 elev=10, azim=135 斜视更好辨认
ax.view_init(elev=25, azim=-60)
ax.set_xlabel('X (左右)')
ax.set_ylabel('Y (前后)')
ax.set_zlabel('Z (上下)')
ax.set_title('back-mod.stl 底部侧视图 (开口位置标注)')
# 等比例
maxr = max(m.bounds[1] - m.bounds[0])
ax.set_xlim(-33, -9); ax.set_ylim(-18, 23); ax.set_zlim(-1, 18)
ax.set_box_aspect((m.bounds[1][0]-m.bounds[0][0], m.bounds[1][1]-m.bounds[0][1], m.bounds[1][2]-m.bounds[0][2]))
plt.tight_layout()
plt.savefig('schematic-openings.png', dpi=110)
print('已保存: schematic-openings.png')
print()
for o in opens:
    c = o['center']; s = o['size']
    print(f"#{o['id']}: 中心({c[0]:.1f},{c[1]:.1f},{c[2]:.1f}) 尺寸({s[0]:.1f}x{s[1]:.1f}x{s[2]:.1f})")
