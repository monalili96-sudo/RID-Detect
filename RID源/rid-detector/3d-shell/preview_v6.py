"""从用户截图的底面/侧面视角渲染新 back-mod.stl"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
for fp in [r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\msyh.ttf', r'C:\Windows\Fonts\simhei.ttf']:
    try: font_manager.fontManager.addfont(fp); break
    except: pass
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

m = trimesh.load('back-mod.stl')
v = m.vertices; f = m.faces
print(f'faces: {len(f)}')

# 用户截图角度: 看外壳底面, 蓝框/红框在底面下方, 顶部有两个凸起
# 推断: 相机在 +Z 上方俯视 (看到底面=长方形 Z=0 那面 + 侧面轮廓)
# 但开口在 X-Y-Z 不同位置, 长方形 #1 在 Z=12-14 (壳的顶部附近)

fig, axes = plt.subplots(1, 2, figsize=(16, 7))

# (A) 俯视 +Z 看 XY + Z=12~14 顶部长方形
ax = axes[0]
ax.set_aspect('equal')
ax.set_title('(A) 俯视图 (从 +Z 上方看底面)', fontsize=12)
step = max(1, len(f) // 3000)
for i in range(0, len(f), step):
    tri = v[f[i]][:, :2]
    ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
            [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.3, alpha=0.5)
# 标新 #1 位置
new_rect = dict(x=[-17, -7], y=[-20.35, -3.25], z=[12.1, 13.9])
ax.add_patch(plt.Rectangle((new_rect['x'][0], new_rect['y'][0]),
                            new_rect['x'][1]-new_rect['x'][0],
                            new_rect['y'][1]-new_rect['y'][0],
                            fill=False, edgecolor='red', lw=2.5, label='新 #1 长方形'))
ax.plot(-12, -11.8, 'r+', markersize=15, mew=2.5)
ax.text(-12, -11.8, '  新#1中心(-12,-11.8)', color='red', fontsize=10, weight='bold')
ax.text(-13, -3, '← 顶边 Z=14 (距顶 3mm)\n   X+1mm 移动', color='red', fontsize=10, weight='bold')
# 原 #1 位置(应该是实心 = 已取消)
orig = dict(x=[-19.5, -10], y=[-20.4, -2.5])
ax.add_patch(plt.Rectangle((orig['x'][0], orig['y'][0]),
                            orig['x'][1]-orig['x'][0],
                            orig['y'][1]-orig['y'][0],
                            fill=False, edgecolor='gray', lw=1, ls='--', alpha=0.5, label='原 #1 位置 (实心=已取消)'))
# 原 #2 位置(实心 = 已删除)
orig2 = dict(x=[-14, -13.5], y=[-14.7, 2.4])
ax.add_patch(plt.Rectangle((orig2['x'][0], orig2['y'][0]),
                            orig2['x'][1]-orig2['x'][0],
                            orig2['y'][1]-orig2['y'][0],
                            fill=False, edgecolor='blue', lw=1, ls='--', alpha=0.5, label='原 #2 位置 (实心=已删除)'))
ax.set_xlabel('X'); ax.set_ylabel('Y')
ax.set_xlim(-33, -9); ax.set_ylim(-18, 23)
ax.legend(fontsize=9, loc='upper right'); ax.grid(True, alpha=0.2)

# (B) 侧面 +Y 看 XZ (看到顶部长方形孔的截面)
ax2 = axes[1]
ax2.set_aspect('equal')
ax2.set_title('(B) 从 +Y 看 (X-Z 投影), 顶部长方形孔的截面', fontsize=12)
for i in range(0, len(f), step):
    tri = v[f[i]][:, [0,2]]
    ax2.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
             [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.3, alpha=0.5)
ax2.add_patch(plt.Rectangle((-17, 12.1), 10, 1.8, fill=False, edgecolor='red', lw=2.5, label='新 #1 长方形'))
ax2.text(-12, 13, '  新 #1', color='red', fontsize=11, weight='bold')
ax2.axhline(14, color='red', lw=0.5, ls='--', alpha=0.5, label='Z=14 (距顶 3mm)')
ax2.axhline(17, color='gray', lw=0.5, ls=':', label='Z=17 模型顶')
ax2.axhline(2, color='orange', lw=0.5, ls='--', alpha=0.5, label='Z=2 SMA 圆孔高度')
ax2.set_xlabel('X'); ax2.set_ylabel('Z')
ax2.set_xlim(-33, -9); ax2.set_ylim(-1, 18)
ax2.legend(fontsize=9); ax2.grid(True, alpha=0.2)

plt.tight_layout()
plt.savefig('preview-v6.png', dpi=110)
print('保存: preview-v6.png')