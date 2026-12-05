"""edit_shell_v6: 重新生成 back-mod.stl
- 加载 back-orig.stl, 加高 5mm
- 保留 SMA 圆孔 (v5)
- 移动红框长方形 #1: 原中心 (-13,-11.8,2.0) → (-12,-11.8,13.0), 尺寸 9.5x17.1x1.8 (X+1mm, Z顶边=17-3=14)
- 删除蓝框长方形 #2 (0.5x17.1x1.6) — 不再挖
"""
import trimesh
import numpy as np
import os


def add_height(mesh, dy):
    b = mesh.bounds
    ymin = b[0][1]; h = b[1][1] - ymin
    if h <= 0: return mesh
    sy = (h + dy) / h
    S = np.eye(4); S[1, 1] = sy
    T1 = trimesh.transformations.translation_matrix([0, -ymin, 0])
    M = np.linalg.inv(T1) @ S @ T1
    new_v = trimesh.transformations.transform_points(mesh.vertices, M)
    return trimesh.Trimesh(vertices=new_v, faces=mesh.faces, process=True)


def drill_hole(mesh, center_xyz, radius, axis='x', ax_range=None, subdivide=1):
    """挖圆孔(沿 axis 轴, 中心 center_xyz, 半径 radius, 轴向范围 ax_range)."""
    m = mesh
    for _ in range(subdivide):
        m = m.subdivide()
    ax_idx = {'x':0,'y':1,'z':2}[axis]
    p1, p2 = (center_xyz[1], center_xyz[2]) if axis=='x' else (center_xyz[0], center_xyz[2]) if axis=='y' else (center_xyz[0], center_xyz[1])
    verts = m.vertices.copy()
    if axis == 'x':
        d = np.sqrt((verts[:,1]-p1)**2 + (verts[:,2]-p2)**2)
    elif axis == 'y':
        d = np.sqrt((verts[:,0]-p1)**2 + (verts[:,2]-p2)**2)
    else:
        d = np.sqrt((verts[:,0]-p1)**2 + (verts[:,1]-p2)**2)
    band = (d >= radius-0.5) & (d <= radius+0.5)
    bi = np.where(band)[0]
    if axis == 'x':
        verts[bi,1] = p1 + (verts[bi,1]-p1)*radius/d[bi]
        verts[bi,2] = p2 + (verts[bi,2]-p2)*radius/d[bi]
    elif axis == 'y':
        verts[bi,0] = p1 + (verts[bi,0]-p1)*radius/d[bi]
        verts[bi,2] = p2 + (verts[bi,2]-p2)*radius/d[bi]
    else:
        verts[bi,0] = p1 + (verts[bi,0]-p1)*radius/d[bi]
        verts[bi,1] = p2 + (verts[bi,1]-p2)*radius/d[bi]
    m.vertices = verts
    faces = m.faces
    centroids = verts[faces].mean(axis=1)
    if axis == 'x':
        d2 = np.sqrt((centroids[:,1]-p1)**2 + (centroids[:,2]-p2)**2)
    elif axis == 'y':
        d2 = np.sqrt((centroids[:,0]-p1)**2 + (centroids[:,2]-p2)**2)
    else:
        d2 = np.sqrt((centroids[:,0]-p1)**2 + (centroids[:,1]-p1)**2)
    keep = d2 >= radius
    if ax_range:
        ax_in = (centroids[:,ax_idx] >= ax_range[0]) & (centroids[:,ax_idx] <= ax_range[1])
        keep = keep | ~ax_in
    return trimesh.Trimesh(vertices=verts, faces=faces[keep], process=True)


def drill_rect(mesh, center_xyz, size_yz, axis='x', ax_range=None, subdivide=1):
    """挖长方体孔(沿 axis 轴, 中心 center_xyz, YZ/XZ/XY 截面尺寸 size_yz, 轴向 ax_range).
    size_yz=(sy, sz) — 另两维尺寸(中心 ± sy/2, ± sz/2)
    """
    m = mesh
    for _ in range(subdivide):
        m = m.subdivide()
    ax_idx = {'x':0,'y':1,'z':2}[axis]
    p1, p2, sp1, sp2 = None, None, None, None
    if axis == 'x':
        p1, p2 = center_xyz[1], center_xyz[2]
        sp1, sp2 = size_yz  # Y 半宽, Z 半高
    elif axis == 'y':
        p1, p2 = center_xyz[0], center_xyz[2]
        sp1, sp2 = size_yz
    else:
        p1, p2 = center_xyz[0], center_xyz[1]
        sp1, sp2 = size_yz
    verts = m.vertices.copy()
    if axis == 'x':
        in_p1 = (verts[:,1] >= p1-sp1/2) & (verts[:,1] <= p1+sp1/2)
        in_p2 = (verts[:,2] >= p2-sp2/2) & (verts[:,2] <= p2+sp2/2)
    elif axis == 'y':
        in_p1 = (verts[:,0] >= p1-sp1/2) & (verts[:,0] <= p1+sp1/2)
        in_p2 = (verts[:,2] >= p2-sp2/2) & (verts[:,2] <= p2+sp2/2)
    else:
        in_p1 = (verts[:,0] >= p1-sp1/2) & (verts[:,0] <= p1+sp1/2)
        in_p2 = (verts[:,1] >= p2-sp2/2) & (verts[:,1] <= p2+sp2/2)
    in_rect = in_p1 & in_p2
    # 边界带(±0.5mm): 径向向内吸附到矩形边界(简化处理 - 不做边界顶点投影, 只删内部面, 孔边缘会粗糙)
    # 对矩形挖孔更精细: 边界顶点投影到最近矩形边 — 略, 简化用细分+删面即可(细分后孔缘仍较整齐)
    m.vertices = verts
    faces = m.faces
    centroids = verts[faces].mean(axis=1)
    if axis == 'x':
        c_in_p1 = (centroids[:,1] >= p1-sp1/2) & (centroids[:,1] <= p1+sp1/2)
        c_in_p2 = (centroids[:,2] >= p2-sp2/2) & (centroids[:,2] <= p2+sp2/2)
    elif axis == 'y':
        c_in_p1 = (centroids[:,0] >= p1-sp1/2) & (centroids[:,0] <= p1+sp1/2)
        c_in_p2 = (centroids[:,2] >= p2-sp2/2) & (centroids[:,2] <= p2+sp2/2)
    else:
        c_in_p1 = (centroids[:,0] >= p1-sp1/2) & (centroids[:,0] <= p1+sp1/2)
        c_in_p2 = (centroids[:,1] >= p2-sp2/2) & (centroids[:,1] <= p2+sp2/2)
    in_c = c_in_p1 & c_in_p2
    keep = ~in_c
    if ax_range:
        ax_in = (centroids[:,ax_idx] >= ax_range[0]) & (centroids[:,ax_idx] <= ax_range[1])
        keep = keep | ~ax_in
    return trimesh.Trimesh(vertices=verts, faces=faces[keep], process=True)


# === 主流程 ===
os.chdir(os.path.dirname(os.path.abspath(__file__)))
back = trimesh.load('back-orig.stl')
front = trimesh.load('front-orig.stl')
back_h = add_height(back, 5.0)
front_h = add_height(front, 5.0)

# 保留 SMA 圆孔(v5 的)
back_d = drill_hole(back_h, (-12, -10, 2), 3.0, axis='x', ax_range=(-16, -8), subdivide=1)
print(f'挖 SMA 圆孔: {len(back_d.faces)} faces')

# 移动后的 #1 (原红框): 中心 (-12, -11.8, 13.0), 尺寸 YZ=(17.1, 1.8), 沿 X, ax_range=(-17, -7)
back_d = drill_rect(back_d, (-12, -11.8, 13.0), (17.1, 1.8), axis='x', ax_range=(-17, -7), subdivide=1)
print(f'挖移动后 #1 长方形: {len(back_d.faces)} faces')

# 蓝框 #2 不挖 (直接删除)

back_d.export('back-mod.stl')
front_h.export('front-mod.stl')
print(f'\n已保存: back-mod.stl, front-mod.stl')
print(f'back-mod bounds: {back_d.bounds}')

# 验证新开口
ol = back_d.outline()
print(f'\nback-mod 大开口(>=10点):')
for i, e in enumerate(ol.entities):
    if len(e.points) < 10: continue
    pts = back_d.vertices[e.points]
    c = pts.mean(axis=0); sz = pts.max(axis=0) - pts.min(axis=0)
    print(f'  #{i+1}: 中心({c[0]:.1f},{c[1]:.1f},{c[2]:.1f}) 尺寸({sz[0]:.1f}x{sz[1]:.1f}x{sz[2]:.1f})')