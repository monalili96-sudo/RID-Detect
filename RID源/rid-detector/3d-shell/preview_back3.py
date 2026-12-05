"""渲染 back3.stl 内部 3D 视角, 标注所有凹刻/开口位置"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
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

# 找"凹刻"特征: 法线朝 +Y 且 Y 接近后壁 (Y > 20)
# 但要排除侧壁 (X 接近 -32 或 -10)
rear_inner = (normals[:, 1] > 0.5) & (cents[:, 1] > 18) & (cents[:, 0] > -30) & (cents[:, 0] < -12)
print(f'\n后壁内壁 (+Y, Y>18, X 中间): {rear_inner.sum()} 面')
ri = cents[rear_inner]
print(f'  X 范围: [{ri[:,0].min():.1f}, {ri[:,0].max():.1f}]')
print(f'  Z 范围: [{ri[:,2].min():.1f}, {ri[:,2].max():.1f}]')

# 密度直方图找两个高密度集群 (两个长方形开口)
xbins = np.arange(-32, -10, 0.5)
zbins = np.arange(0, 24, 0.5)
H, xe, ze = np.histogram2d(ri[:,0], ri[:,2], bins=[xbins, zbins])
import scipy.ndimage as ndi
max_d = H.max(); mean_d = H[H>0].mean() if (H>0).any() else 0
labels, n = ndi.label(H > max(mean_d*2, 50))
print(f'  高密度集群: {n} 个')
for i in range(1, n+1):
    cluster = np.argwhere(labels == i)
    if len(cluster) < 3: continue
    cx = (xe[cluster[:,0].min()] + xe[cluster[:,0].max()+1]) / 2
    cz = (ze[cluster[:,1].min()] + ze[cluster[:,1].max()+1]) / 2
    wx = xe[cluster[:,0].max()+1] - xe[cluster[:,0].min()]
    wz = ze[cluster[:,1].max()+1] - ze[cluster[:,1].min()]
    n_faces = H[labels==i].sum()
    if n_faces < 100: continue
    print(f'    集群 #{i}: 中心(X={cx:.1f}, Z={cz:.1f}) 宽 X={wx:.1f}×Z={wz:.1f} 面数={n_faces:.0f}')

# 渲染 4 个视角
fig = plt.figure(figsize=(16, 12))
for col, (elev, azim, title) in enumerate([
    (20, -90, '(A) 后面正视 (从 +Y 看 -Y)'),
    (20, 0, '(B) 前面正视 (从 -Y 看 +Y, 反向)'),
    (20, 90, '(C) 前面正视 (从 -Y 看 +Y)'),
    (0, 90, '(D) 顶视 (从 +Z 看)'),
]):
    ax = fig.add_subplot(2, 2, col+1, projection='3d')
    # 半透明线框
    step = max(1, len(f) // 1500)
    for i in range(0, len(f), step):
        tri = v[f[i]]
        ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
                [tri[0,1], tri[1,1], tri[2,1], tri[0,1]],
                [tri[0,2], tri[1,2], tri[2,2], tri[0,2]],
                color='steelblue', lw=0.15, alpha=0.5)
    # 高亮后壁内壁面 (凹刻)
    for i in np.where(rear_inner)[0]:
        tri = v[f[i]]
        ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
                [tri[0,1], tri[1,1], tri[2,1], tri[0,1]],
                [tri[0,2], tri[1,2], tri[2,2], tri[0,2]],
                color='red', lw=0.5, alpha=0.8)
    # 标记集群中心
    for i in range(1, n+1):
        cluster = np.argwhere(labels == i)
        if len(cluster) < 3: continue
        n_faces = H[labels==i].sum()
        if n_faces < 100: continue
        cx = (xe[cluster[:,0].min()] + xe[cluster[:,0].max()+1]) / 2
        cz = (ze[cluster[:,1].min()] + ze[cluster[:,1].max()+1]) / 2
        ax.scatter([cx], [22], [cz], color='yellow', s=200, edgecolor='black', marker='o', depthshade=False)
        ax.text(cx, 22, cz, f' #{i}\nX={cx:.0f},Z={cz:.0f}', color='yellow', fontsize=9, weight='bold', ha='center')
    ax.set_xlabel('X'); ax.set_ylabel('Y'); ax.set_zlabel('Z')
    ax.set_title(title, fontsize=11)
    ax.view_init(elev=elev, azim=azim)
    ax.set_box_aspect((40, 40, 24))
plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\back3-views.png', dpi=110)
print('\n保存: back3-views.png')
