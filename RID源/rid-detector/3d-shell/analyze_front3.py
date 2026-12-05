"""从内部视角渲染 front3.stl, 找出两个长方形开口的位置和尺寸"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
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

# 找前壁 (-Y 面) 附近的 "洞" 区域: 在前面 -Y≈-22 表面附近有内部延伸的长方形
# 切片法: 沿 X 切 5 片, 看 YZ 截面有没有长方形空洞
print('\n=== 沿 X 切 5 片 (YZ 截面) 找前壁开口 ===')
slices_x = [15, 25, 30, 35, 45]
fig, axes = plt.subplots(1, len(slices_x), figsize=(25, 5))
for ax, sx in zip(axes, slices_x):
    sl = m.section(plane_origin=[sx, 0, 0], plane_normal=[1, 0, 0])
    if sl is None or len(sl.vertices) == 0:
        ax.set_title(f'X={sx}: 空')
        continue
    # 把切片顶点画在 YZ 平面
    p = sl.vertices[:, [1, 2]]  # Y, Z
    # 找最大多边形(可能多个, 取最长的)
    if hasattr(sl, 'polygons_full') and len(sl.polygons_full) > 0:
        for poly in sl.polygons_full[:3]:
            ax.plot(poly[:, 1], poly[:, 0], 'b-', lw=1.5)
            # 多边形面积
            from shapely.geometry import Polygon
            try:
                shp = Polygon(poly[:, :2])
                print(f'  X={sx} 多边形 {len(poly)} 顶点, 面积={shp.area:.1f}')
            except: pass
    ax.set_title(f'X={sx} 切片'); ax.set_xlabel('Z'); ax.set_ylabel('Y')
    ax.set_aspect('equal'); ax.grid(True, alpha=0.3)
    # 标前壁位置 Y=-22
    ax.axhline(-22, color='r', lw=0.5, ls='--', label='Y=-22 (前壁)')
    ax.set_ylim(-25, 22); ax.set_xlim(0, 30)
plt.tight_layout()
plt.savefig(r'C:\Users\lee\Desktop\rid建模\slices-front3.png', dpi=110)
print('保存: slices-front3.png')

# 用 trimesh 的 contains 检测, 或者直接找 "前壁" 面上 "凹进去" 的区域
# 找所有面, 标记"前壁"面 (Y 接近 -22 且法线朝 -Y)
print('\n=== 前壁面 (-Y 法线) 分析 ===')
face_normals = m.face_normals
front_face_mask = (face_normals[:, 1] < -0.9)  # 法线朝 -Y
print(f'前壁面数: {front_face_mask.sum()}')
front_faces = f[front_face_mask]
front_centroids = v[front_faces].mean(axis=1)
print(f'前壁面 Y 范围: [{front_centroids[:,1].min():.2f}, {front_centroids[:,1].max():.2f}]')
print(f'前壁面 X 范围: [{front_centroids[:,0].min():.2f}, {front_centroids[:,0].max():.2f}]')
print(f'前壁面 Z 范围: [{front_centroids[:,2].min():.2f}, {front_centroids[:,2].max():.2f}]')

# 找前壁上的"凸起" (Z 比周围高) 或"凹陷" (Z 比周围低, 可能是开口)
# 简单法: 把前壁面按 (X, Z) 网格化, 看 Z 值是否均匀
# 凸起: 一些面 Z > 平均
print(f'前壁面 Z 平均: {front_centroids[:,2].mean():.2f}')
print(f'前壁面 Z 中位数: {np.median(front_centroids[:,2]):.2f}')
print(f'前壁面 Z 分布: 0-3%={(front_centroids[:,2] < np.percentile(front_centroids[:,2], 3)).sum()}, 97-100%={(front_centroids[:,2] > np.percentile(front_centroids[:,2], 97)).sum()}')
