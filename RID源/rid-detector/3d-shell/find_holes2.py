"""渲染前壁内表面 (Y≈-21) 的 Z 高度热力图, 找凹刻/开口位置"""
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
normals = m.face_normals
cents = v[f].mean(axis=1)

# 前壁内表面 = 法线朝 +Y (前壁是 Y=-22 朝 -Y 的墙, 内壁法线朝 +Y)
# 但前面结果 +Y 法线 = 0 → 可能前壁没有内壁(整面朝 -Y)
# 改: 找"前壁区域所有面" (Y 在 -22 到 -20, 任何法线), 按 X-Z 位置画"面法线方向"颜色
front_mask = (cents[:, 1] > -22) & (cents[:, 1] < -19.5)
print(f'前壁区域面数: {front_mask.sum()}')
print(f'  X 范围: [{cents[front_mask,0].min():.1f}, {cents[front_mask,0].max():.1f}]')
print(f'  Z 范围: [{cents[front_mask,2].min():.1f}, {cents[front_mask,2].max():.1f}]')

# 关键: 开口"穿透"前壁 = 前壁被打穿, 开口位置的面是开口内壁 (法线朝 +X/-X)
# 法线朝 ±X 的面在 Y 接近 -22 → 开口侧壁
side_mask = front_mask & (np.abs(normals[:, 0]) > 0.5)
print(f'\n前壁 ±X 法线 (开口侧壁) 面: {side_mask.sum()}')
side = cents[side_mask]
side_n = normals[side_mask]
print(f'  X 范围: [{side[:,0].min():.1f}, {side[:,0].max():.1f}]')
print(f'  Z 范围: [{side[:,2].min():.1f}, {side[:,2].max():.1f}]')
print(f'  Y 范围: [{side[:,1].min():.2f}, {side[:,1].max():.2f}]')

# 法线朝 +X (开口左内壁, X 较小)
left_mask = side_mask & (normals[:, 0] > 0.5)
right_mask = side_mask & (normals[:, 0] < -0.5)
print(f'\n法线 +X (开口左内壁) 面: {left_mask.sum()}')
if left_mask.sum() > 0:
    print(f'  X 范围: [{cents[left_mask,0].min():.1f}, {cents[left_mask,0].max():.1f}]')
    print(f'  Z 范围: [{cents[left_mask,2].min():.1f}, {cents[left_mask,2].max():.1f}]')
print(f'法线 -X (开口右内壁) 面: {right_mask.sum()}')
if right_mask.sum() > 0:
    print(f'  X 范围: [{cents[right_mask,0].min():.1f}, {cents[right_mask,0].max():.1f}]')
    print(f'  Z 范围: [{cents[right_mask,2].min():.1f}, {cents[right_mask,2].max():.1f}]')

# 找 ±Z 法线面 (开口上下内壁, 前壁的上下内边)
z_mask = front_mask & (np.abs(normals[:, 2]) > 0.5)
print(f'\n法线 ±Z (开口上下内壁) 面: {z_mask.sum()}')
if z_mask.sum() > 0:
    z_faces = cents[z_mask]
    z_n = normals[z_mask]
    print(f'  X 范围: [{z_faces[:,0].min():.1f}, {z_faces[:,0].max():.1f}]')
    print(f'  Y 范围: [{z_faces[:,1].min():.2f}, {z_faces[:,1].max():.2f}]')
    # +Z (开口上沿底面) vs -Z (开口下沿顶面)
    up_mask = z_mask & (normals[:, 2] > 0.5)
    dn_mask = z_mask & (normals[:, 2] < -0.5)
    print(f'  +Z (上沿, 顶面朝上): {up_mask.sum()} 面')
    print(f'  -Z (下沿, 顶面朝下): {dn_mask.sum()} 面')

# 找"前壁内表面 Z 高度分布" - 找凹刻(开口)位置
# 把前壁面按 (X, Z) 网格化, 看每个网格内面数
# 凹刻位置的"底面"在 Z 较低(凹陷底)
# 开口边缘"凸起"在 Z 较高
# 直接散点图
fig, ax = plt.subplots(1, 1, figsize=(12, 8))
# 前壁面 (Y 接近 -22)
front_y = -22
ymask = (cents[:, 1] > -22.3) & (cents[:, 1] < -20.5)
sub = cents[ymask]
sub_n = normals[ymask]
# 用 X-Z 散点, 颜色 = 法线 Y 分量 (蓝=-Y朝外, 红=+Y朝内)
ax.scatter(sub[:, 0], sub[:, 2], c=sub_n[:, 1], cmap='coolwarm', s=8, alpha=0.6)
ax.set_xlabel('X'); ax.set_ylabel('Z')
ax.set_title(f'前壁 (Y=-22) 表面散点图\n颜色: 蓝=-Y(外壁) 红=+Y(内壁/凹刻底面)')
ax.axvline(10.5, color='gray', lw=0.5, ls=':', label='前壁 X 范围')
ax.axvline(56.6, color='gray', lw=0.5, ls=':')
ax.set_xlim(8, 58); ax.set_ylim(0, 30); ax.grid(True, alpha=0.3)
# 标 ±X 法线 (开口侧壁) 位置
if side_mask.sum() > 0:
    side = cents[side_mask]
    ax.plot(side[:, 0], side[:, 2], 'ko', markersize=3, alpha=0.5, label=f'开口侧壁 ({side_mask.sum()}面)')
ax.legend(loc='upper left', fontsize=9)
plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\front3-walls-scatter.png', dpi=110)
print('\n保存: front3-walls-scatter.png')
