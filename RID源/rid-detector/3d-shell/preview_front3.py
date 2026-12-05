"""渲染 front3.stl 真实状态 (3 个视角, 与用户图 1/2 对照)"""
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

m = trimesh.load(r'C:\Users\lee\Desktop\rid建模\front3.stl')
v = m.vertices; f = m.faces
print(f'faces: {len(f)}, bounds: {m.bounds}')

# 用户图 1 是 "前面" 视角(能看到两个长方形 + 右侧 SMA 孔)
# 用户图 2 是 "侧面" 视角(能看到细长槽)
# 渲染: 俯视 (XY), 前视 (-Y 朝 +Y), 侧视 (+X 朝 -X)
fig, axes = plt.subplots(1, 3, figsize=(18, 6))

step = max(1, len(f) // 2000)
for col, (proj_ax, title) in enumerate([
    ([0,1], '(A) 俯视 +Z → XY'),
    ([1,2], '(B) 前视 -Y → YZ'),
    ([0,2], '(C) 侧视 -X → XZ')
]):
    ax = axes[col]
    ax.set_aspect('equal'); ax.set_title(title, fontsize=11)
    for i in range(0, len(f), step):
        tri = v[f[i]][:, proj_ax]
        ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
                [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.4, alpha=0.6)
    ax.set_xlabel(['X','Y','X'][proj_ax[0]])
    ax.set_ylabel(['Y','Z','Z'][proj_ax[1]])
    ax.grid(True, alpha=0.2)
plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\preview-front3-actual.png', dpi=110)
print(f'已保存: preview-front3-actual.png')
