"""RID H589 外壳编辑 v4
1. 加高 5mm（只缩 Y）
2. 挖 6mm SMA 圆孔：
   - 细分网格 2 次（让面足够密）
   - 找到圆柱内的顶点，直接删除（连带面一起删）
   - 圆柱边界附近的顶点径向归一化到 r=3（让孔边缘是规整圆）
   - 用 ax_range 限制圆柱沿轴范围（穿透单侧壁面）
3. 孔位置改到 X=-12（用户切片软件视角的"左下角"）
"""
import trimesh
import numpy as np

def add_height(mesh, dy):
    b = mesh.bounds
    ymin = b[0][1]
    h = b[1][1] - ymin
    if h <= 0:
        return mesh
    scale_y = (h + dy) / h
    S = np.eye(4); S[1, 1] = scale_y
    T1 = trimesh.transformations.translation_matrix([0, -ymin, 0])
    M = np.linalg.inv(T1) @ S @ T1
    new_verts = trimesh.transformations.transform_points(mesh.vertices, M)
    return trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)


def drill_hole(mesh, center_xyz, radius, axis='x', ax_range=None):
    """挖 6mm 圆孔。
    核心思路: 细分 → 顶点径向投影到圆柱面 → 删内部面 → 孔边缘是规整圆
    """
    # 细分 2 次, 面数 ~16 倍
    m = mesh.subdivide().subdivide()
    if axis == 'x':
        ax_idx = 0; p1, p2 = center_xyz[1], center_xyz[2]
    elif axis == 'y':
        ax_idx = 1; p1, p2 = center_xyz[0], center_xyz[2]
    else:
        ax_idx = 2; p1, p2 = center_xyz[0], center_xyz[1]
    verts = m.vertices.copy()
    faces = m.faces
    # 算每个顶点在圆柱投影面上的距离
    if axis == 'x':
        d = np.sqrt((verts[:, 1] - p1) ** 2 + (verts[:, 2] - p2) ** 2)
    elif axis == 'y':
        d = np.sqrt((verts[:, 0] - p1) ** 2 + (verts[:, 2] - p2) ** 2)
    else:
        d = np.sqrt((verts[:, 0] - p1) ** 2 + (verts[:, 1] - p2) ** 2)
    # 顶点分类: 内部(d<r-0.5) / 边界(r-0.5<=d<=r+0.5) / 外部(d>r+0.5)
    # 边界顶点: 径向归一化到 r (YZ 坐标在 r 上, X 坐标不变)
    band_mask = (d >= radius - 0.5) & (d <= radius + 0.5)
    band_idx = np.where(band_mask)[0]
    if axis == 'x':
        verts[band_idx, 1] = p1 + (verts[band_idx, 1] - p1) * radius / d[band_idx]
        verts[band_idx, 2] = p2 + (verts[band_idx, 2] - p2) * radius / d[band_idx]
    elif axis == 'y':
        verts[band_idx, 0] = p1 + (verts[band_idx, 0] - p1) * radius / d[band_idx]
        verts[band_idx, 2] = p2 + (verts[band_idx, 2] - p2) * radius / d[band_idx]
    else:
        verts[band_idx, 0] = p1 + (verts[band_idx, 0] - p1) * radius / d[band_idx]
        verts[band_idx, 1] = p2 + (verts[band_idx, 1] - p1) * radius / d[band_idx]
    m.vertices = verts
    # 删面: 面心 YZ 距离 < r AND 轴向坐标在 ax_range 内
    new_verts = m.vertices
    new_faces = m.faces
    centroids = new_verts[new_faces].mean(axis=1)
    if axis == 'x':
        d2 = np.sqrt((centroids[:, 1] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    elif axis == 'y':
        d2 = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    else:
        d2 = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 1] - p2) ** 2)
    keep = d2 >= radius
    if ax_range:
        ax_in = (centroids[:, ax_idx] >= ax_range[0]) & (centroids[:, ax_idx] <= ax_range[1])
        keep = keep | ~ax_in  # 圆柱外的面全部保留
    new_faces = new_faces[keep]
    return trimesh.Trimesh(vertices=new_verts, faces=new_faces, process=True)


import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
back = trimesh.load('back-orig.stl')
front = trimesh.load('front-orig.stl')

print(f'back-orig:  X[{back.bounds[0][0]:.2f},{back.bounds[1][0]:.2f}] Y[{back.bounds[0][1]:.2f},{back.bounds[1][1]:.2f}] Z[{back.bounds[0][2]:.2f},{back.bounds[1][2]:.2f}]')
print(f'front-orig: X[{front.bounds[0][0]:.2f},{front.bounds[1][0]:.2f}] Y[{front.bounds[0][1]:.2f},{front.bounds[1][1]:.2f}] Z[{front.bounds[0][2]:.2f},{front.bounds[1][2]:.2f}]')

# 1) 加高 5mm
back_h = add_height(back, 5.0)
front_h = add_height(front, 5.0)
print(f'\n[1] 加高 5mm:')
print(f'  back  新 Y[{back_h.bounds[0][1]:.2f},{back_h.bounds[1][1]:.2f}], X/Z 不变')
print(f'  front 新 Y[{front_h.bounds[0][1]:.2f},{front_h.bounds[1][1]:.2f}], X/Z 不变')

# 2) 挖 SMA 圆孔 - 位置: X=-12, Y=-10, Z=2
#    X=-12: 用户切片软件视角的"左下角" (X 镜像后)
#    Y=-10: 距 Y 底边 -17 有 7mm (满足"留距离")
#    Z=2:   距 Z 底面 0 有 2mm
#    沿 X 方向穿透, ax_range=(-16, -8) 4mm 壁厚
print('\n[2] back 挖 SMA 圆孔 (X=-12, Y=-10, Z=2, r=3=6mm, 沿 X 方向):')
back_d = drill_hole(back_h, (-12, -10, 2), 3.0, axis='x', ax_range=(-16, -8))
print(f'  back 挖孔后: {len(back_d.faces)} faces')

back_d.export('back-mod.stl')
front_h.export('front-mod.stl')
print('\n已保存: back-mod.stl, front-mod.stl')

# 验证: X=-12 切片应该有 6mm 圆孔
slc = back_d.section(plane_origin=[-12, 0, 0], plane_normal=[1, 0, 0])
if slc is not None and len(slc.vertices) > 0:
    v3d = slc.vertices
    d = np.sqrt((v3d[:, 1] - (-10)) ** 2 + (v3d[:, 2] - 2) ** 2)
    print(f'\nX=-12 切片验证: 总顶点 {len(v3d)}, 孔心 r<3: {(d<3).sum()}, 孔周 r=3-5: {((d>=3)&(d<5)).sum()}')

# 渲染预览
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(12, 6))
v = back_d.vertices; f = back_d.faces
ax = axes[0]
ax.triplot(v[:, 0], v[:, 1], f, color='#444', lw=0.3)
ax.plot([-12], [-10], 'ro', markersize=15, label='Hole (X=-12, Y=-10)')
ax.set_title('Top View (X-Y)')
ax.set_xlabel('X'); ax.set_ylabel('Y')
ax.axvline(x=-32, color='b', lw=0.5, label='X=-32')
ax.axvline(x=-10, color='g', lw=0.5, label='X=-10')
ax.axhline(y=-17, color='r', lw=0.5, label='Y=-17')
ax.legend(fontsize=7); ax.set_aspect('equal')
ax.set_xlim(-35, -8); ax.set_ylim(-20, 25)
# 等轴
ax2 = axes[1]
import math
a, b = -math.radians(30), math.radians(30)
v3 = v.copy()
v_iso = v3.copy()
v_iso[:, 0] = v[:, 0] * math.cos(a) - v[:, 1] * math.sin(a)
v_iso[:, 1] = v[:, 0] * math.sin(a) + v[:, 1] * math.cos(a)
v3d = v_iso.copy()
v3d[:, 1] = v_iso[:, 1] * math.cos(b) - v[:, 2] * math.sin(b)
v3d[:, 2] = v_iso[:, 1] * math.sin(b) + v[:, 2] * math.cos(b)
f_xy = (v3d[f, 0:2].mean(axis=1))  # 三角形在 XY 平面
# 简化的 2D 投影
for i in range(0, len(f), max(1, len(f)//1500)):
    tri = v3d[f[i]]
    ax2.plot([tri[0, 0], tri[1, 0], tri[2, 0], tri[0, 0]],
             [tri[0, 1], tri[1, 1], tri[2, 1], tri[0, 1]], 'k-', lw=0.2)
# 孔等轴投影
hx = -12 * math.cos(a) - (-10) * math.sin(a)
hy_in = -12 * math.sin(a) + (-10) * math.cos(a)
hy_out = hy_in * math.cos(b) - 2 * math.sin(b)
ax2.plot([hx], [hy_out], 'ro', markersize=12, label='Hole')
ax2.set_title('Isometric View')
ax2.set_aspect('equal'); ax2.legend(fontsize=7)
plt.tight_layout()
plt.savefig('back-mod-v4-preview.png', dpi=100)
print('预览: back-mod-v4-preview.png')
print('\n完成')
