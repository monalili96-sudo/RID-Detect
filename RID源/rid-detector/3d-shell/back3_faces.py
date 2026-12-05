"""back3.stl 简单 2D 投影渲染 - 前面/侧面/底面, 方便对照用户图 1/2"""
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

m = trimesh.load(r'C:\Users\lee\Desktop\rid建模\back3.stl')
v = m.vertices; f = m.faces
normals = m.face_normals
cents = v[f].mean(axis=1)

# 用 face 法线方向着色: -Y (朝前/外) 蓝, +Y (朝后/内) 红, ±X/±Z 其他
ncolors = np.zeros((len(f), 3))
ncolors[(normals[:,1] < -0.5)] = [0.2, 0.5, 1.0]  # 蓝
ncolors[(normals[:,1] >  0.5)] = [1.0, 0.3, 0.3]  # 红
ncolors[(normals[:,0] < -0.5) | (normals[:,0] >  0.5)] = [0.3, 0.9, 0.3]  # 绿
ncolors[(normals[:,2] < -0.5) | (normals[:,2] >  0.5)] = [0.9, 0.9, 0.3]  # 黄
# 默认: 灰
default = (np.abs(ncolors).sum(axis=1) == 0)
ncolors[default] = [0.7, 0.7, 0.7]

fig, axes = plt.subplots(1, 4, figsize=(22, 5))
# 视图 1: 后面正视 (从 +Y 看 -Y, 用户图 1 类似)
ax = axes[0]; ax.set_aspect('equal'); ax.set_title('(1) 后面正视 (Y → +Y 方向看)')
for i in range(0, len(f), max(1, len(f)//3000)):
    tri = v[f[i]][:, [0, 2]]  # X, Z
    poly = np.vstack([tri, tri[0:1]])
    ax.fill(poly[:,0], poly[:,1], color=ncolors[i], alpha=0.5, edgecolor=ncolors[i]*0.5, lw=0.1)
ax.set_xlabel('X'); ax.set_ylabel('Z'); ax.grid(True, alpha=0.2)
ax.set_xlim(-34, -8); ax.set_ylim(-2, 25)
# 视图 2: 前面正视 (从 -Y 看 +Y, 反向) - 把 X 翻转显示
ax = axes[1]; ax.set_aspect('equal'); ax.set_title('(2) 前面正视 (X 翻转, 像从前面看)')
for i in range(0, len(f), max(1, len(f)//3000)):
    tri = v[f[i]][:, [0, 2]]
    poly = np.vstack([tri, tri[0:1]])
    ax.fill(poly[:,0], poly[:,1], color=ncolors[i], alpha=0.5, edgecolor=ncolors[i]*0.5, lw=0.1)
ax.set_xlabel('X'); ax.set_ylabel('Z'); ax.grid(True, alpha=0.2)
ax.set_xlim(-34, -8); ax.set_ylim(-2, 25)
# 视图 3: 侧壁 (X ≈ -32 那一面, Y-Z)
ax = axes[2]; ax.set_aspect('equal'); ax.set_title('(3) 左侧面 (X ≈ -32, Y-Z)')
side_x_mask = (cents[:, 0] < -28)
side_faces = np.where(side_x_mask)[0]
for i in side_faces[::max(1, len(side_faces)//3000)]:
    tri = v[f[i]][:, [1, 2]]  # Y, Z
    poly = np.vstack([tri, tri[0:1]])
    ax.fill(poly[:,0], poly[:,1], color=ncolors[i], alpha=0.5, edgecolor=ncolors[i]*0.5, lw=0.1)
ax.set_xlabel('Y'); ax.set_ylabel('Z'); ax.grid(True, alpha=0.2)
ax.set_xlim(-18, 23); ax.set_ylim(-2, 25)
# 视图 4: 侧壁 (X ≈ -10 那一面, Y-Z, 右侧)
ax = axes[3]; ax.set_aspect('equal'); ax.set_title('(4) 右侧面 (X ≈ -10, Y-Z)')
side_x_mask = (cents[:, 0] > -14)
side_faces = np.where(side_x_mask)[0]
for i in side_faces[::max(1, len(side_faces)//3000)]:
    tri = v[f[i]][:, [1, 2]]
    poly = np.vstack([tri, tri[0:1]])
    ax.fill(poly[:,0], poly[:,1], color=ncolors[i], alpha=0.5, edgecolor=ncolors[i]*0.5, lw=0.1)
ax.set_xlabel('Y'); ax.set_ylabel('Z'); ax.grid(True, alpha=0.2)
ax.set_xlim(-18, 23); ax.set_ylim(-2, 25)
# 图例 (颜色含义)
from matplotlib.patches import Patch
legend = [Patch(color=[0.2,0.5,1.0], label='外壁 (-Y)'),
          Patch(color=[1.0,0.3,0.3], label='内壁 (+Y) 凹刻底'),
          Patch(color=[0.3,0.9,0.3], label='侧壁 (±X)'),
          Patch(color=[0.9,0.9,0.3], label='顶/底壁 (±Z)')]
fig.legend(handles=legend, loc='upper center', ncol=4, fontsize=10)
plt.tight_layout(rect=[0, 0, 1, 0.95])
plt.savefig(r'C:\Users\lee\Desktop\rid建模\back3-faces.png', dpi=110)
print('保存: back3-faces.png')
