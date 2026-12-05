"""渲染 back3.stl 内部视角, 找两个长方形 + 侧面细长槽"""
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
print(f'back3: {len(f)} faces, bounds: {m.bounds}')

# 后壁内壁面 (+Y 法线, Y > 14)
back_inner = (normals[:, 1] > 0.3) & (cents[:, 1] > 14)
bi = cents[back_inner]
print(f'\n后壁内壁面: {back_inner.sum()}')
print(f'  X 范围: [{bi[:,0].min():.1f}, {bi[:,0].max():.1f}]')
print(f'  Z 范围: [{bi[:,2].min():.1f}, {bi[:,2].max():.1f}]')

# 找两个长方形开口: 在 X-Z 平面看后壁内壁面的密度分布
# 凹刻底面 = 局部 Z 较低 (在 X 某个范围内)
# 找 "后壁内壁" 在 X-Z 平面的簇
# 用 2D 直方图分箱找"密度异常"区域
xbins = np.arange(-32, -10, 1.0)
zbins = np.arange(0, 24, 1.0)
H, xedges, zedges = np.histogram2d(bi[:,0], bi[:,2], bins=[xbins, zbins])
# 找密度 > 周围 3 倍的格 = 凹刻/凸起位置 (开口底面在凹处)
fig, ax = plt.subplots(1, 1, figsize=(12, 8))
im = ax.pcolormesh(xedges, zedges, H.T, cmap='hot', shading='auto')
ax.set_xlabel('X'); ax.set_ylabel('Z')
ax.set_title(f'back3.stl 后壁内壁面 (法线+Y, Y>14) 密度分布\n{back_inner.sum()} 面, 颜色越亮=内壁面越密 (凹刻/凸起位置)')
ax.axvline(-10, color='cyan', lw=0.5, ls=':', label='后壁 X 范围')
ax.axvline(-32, color='cyan', lw=0.5, ls=':')
plt.colorbar(im, ax=ax, label='面密度')
# 标高密度集群
import scipy.ndimage as ndi
max_dens = H.max()
mean_dens = H[H>0].mean() if (H>0).any() else 0
thresh = max(mean_dens * 3, 10)
print(f'\n高密度阈值: {thresh:.1f} (max={max_dens}, mean={mean_dens:.1f})')
labels, n = ndi.label(H > thresh)
print(f'找到 {n} 个高密度集群:')
for i in range(1, n+1):
    cluster = np.argwhere(labels == i)
    if len(cluster) == 0: continue
    cx = (xedges[cluster[:,0].min()] + xedges[cluster[:,0].max()+1]) / 2
    cz = (zedges[cluster[:,1].min()] + zedges[cluster[:,1].max()+1]) / 2
    wx = xedges[cluster[:,0].max()+1] - xedges[cluster[:,0].min()]
    wz = zedges[cluster[:,1].max()+1] - zedges[cluster[:,1].min()]
    n_faces = H[labels==i].sum()
    print(f'  集群 #{i}: 中心 X={cx:.1f} Z={cz:.1f} 宽 X={wx:.1f} Z={wz:.1f} 面数={n_faces}')
    # 在图上标
    color = ['red', 'blue', 'green', 'orange', 'purple', 'brown'][i%6]
    ax.add_patch(plt.Rectangle((xedges[cluster[:,0].min()], zedges[cluster[:,1].min()]),
                               wx, wz, fill=False, edgecolor=color, lw=2))
    ax.text(cx, cz, f'#{i}', color=color, fontsize=12, weight='bold', ha='center', va='center')

# 侧面细长槽: 在 -X 方向壁 (X 接近 -32) 法线 +X (内壁) 的面
side_inner = (normals[:, 0] > 0.3) & (cents[:, 0] > -31)
si = cents[side_inner]
print(f'\n侧壁内壁面 (法线+X, X>-31): {side_inner.sum()}')
if side_inner.sum() > 0:
    print(f'  Y 范围: [{si[:,1].min():.1f}, {si[:,1].max():.1f}]')
    print(f'  Z 范围: [{si[:,2].min():.1f}, {si[:,2].max():.1f}]')
    # 找 Z 中间高度的"细长槽" = Y 贯透, Z 在某窄带
    # 画 2D 分布 (Y-Z 平面)
    fig2, ax2 = plt.subplots(1, 1, figsize=(10, 6))
    ax2.scatter(si[:, 1], si[:, 2], s=3, alpha=0.5)
    ax2.set_xlabel('Y'); ax2.set_ylabel('Z')
    ax2.set_title(f'侧壁内壁 (法线+X) - Y-Z 分布 ({side_inner.sum()} 面)')
    ax2.set_aspect('equal'); ax2.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(r'C:\Users\lee\Desktop\rid建模\back3-side.png', dpi=110)
    print('保存: back3-side.png')

plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\back3-density.png', dpi=110)
print('保存: back3-density.png')
