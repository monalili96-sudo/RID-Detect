"""从内部 3D 视角渲染 front3.stl, 显示两个长方形开口 + 标注"""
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

m = trimesh.load(r'C:\Users\lee\Desktop\rid建模\front3.stl')
v = m.vertices; f = m.faces
print(f'faces: {len(f)}')
print(f'bounds: {m.bounds}')

# 用户图: 从外壳内部斜向上看, 能看到内壁 + 两个穿孔长方形
# 渲染: matplotlib 3D, 相机在 (-5, 5, 15) 朝 (33, -8, 15) 看(从内左下看内右上)
fig = plt.figure(figsize=(14, 10))
ax = fig.add_subplot(111, projection='3d')

# 用半透明色块渲染所有面
mesh = Poly3DCollection(v[f], alpha=0.3, facecolor='lightsteelblue', edgecolor='steelblue', linewidth=0.05)
ax.add_collection3d(mesh)

# 计算每个面心, 标记"前壁"上的凸起/凹陷位置
cents = v[f].mean(axis=1)
normals = m.face_normals
# 找前壁面 (Y 接近 -22, 法线朝 -Y) — 可能是开孔的内壁面
front_mask = (normals[:, 1] < -0.5) & (cents[:, 1] > -21.5)  # 接近前壁
print(f'前壁面数: {front_mask.sum()}')
front_c = cents[front_mask]
# 找前壁上"低 Z"区域(开孔下沿) 和 "凸起"(按钮等)
print(f'前壁面 X 范围: [{front_c[:,0].min():.1f}, {front_c[:,0].max():.1f}]')
print(f'前壁面 Z 范围: [{front_c[:,2].min():.1f}, {front_c[:,2].max():.1f}]')

# 简单看: 把前壁面按 (X, Z) 网格化, 看哪些区域 Z 较低(开孔)
# 凸起(按钮) Z 应在 24-27 之间, 开孔附近 Z 应较低
# 用 Z 分布找异常低的面
z_low = front_c[:, 2] < np.percentile(front_c[:, 2], 30)
print(f'\n前壁面 Z 较低 30% ({z_low.sum()} 面):')
print(f'  X 范围: [{front_c[z_low,0].min():.1f}, {front_c[z_low,0].max():.1f}]')
print(f'  Z 范围: [{front_c[z_low,2].min():.1f}, {front_c[z_low,2].max():.1f}]')

# 标出两个可能的开口 (前壁 Z 较低的 X-Z 集群)
# 简单分箱: 把 X 分成区间, 看每个区间 Z 是否低
xbins = [15, 22, 28, 35, 42, 48, 55]
print('\n=== 前壁 X 区间分析 (找低 Z 区域 = 开孔) ===')
for i in range(len(xbins)-1):
    mask = (front_c[:,0] >= xbins[i]) & (front_c[:,0] < xbins[i+1])
    if mask.sum() > 0:
        z_min = front_c[mask, 2].min()
        z_max = front_c[mask, 2].max()
        z_mean = front_c[mask, 2].mean()
        print(f'  X[{xbins[i]:2d},{xbins[i+1]:2d}]: {mask.sum():3d} 面, Z[{z_min:5.1f},{z_max:5.1f}] 平均={z_mean:5.1f}')

# 绘制前壁面(带颜色: Z 低 = 蓝, Z 高 = 红)
ax.scatter(front_c[:,0], front_c[:,1], front_c[:,2], c=front_c[:,2], cmap='coolwarm', s=2, alpha=0.8)
ax.set_xlabel('X'); ax.set_ylabel('Y'); ax.set_zlabel('Z')
# 相机从内部看: 位置 (-5, 5, 15) 朝 (35, -15, 13) — 类似用户图角度
ax.view_init(elev=15, azim=-65)
ax.set_title('front3.stl 内部视角 (前壁面颜色: 蓝=低Z, 红=高Z)', fontsize=12)
# 等比例
ax.set_box_aspect((m.bounds[1][0]-m.bounds[0][0], m.bounds[1][1]-m.bounds[0][1], m.bounds[1][2]-m.bounds[0][2]))
plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\preview-inside-front3.png', dpi=110)
print('\n保存: preview-inside-front3.png')
