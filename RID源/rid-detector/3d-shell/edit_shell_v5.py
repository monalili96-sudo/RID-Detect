"""edit_shell_v5: 优化版（1 次细分 + 顶点径向投影 = 文件小 + 圆孔）
"""
import trimesh
import numpy as np
import os

def add_height(mesh, dy):
    b = mesh.bounds
    ymin = b[0][1]
    h = b[1][1] - ymin
    if h <= 0: return mesh
    scale_y = (h + dy) / h
    S = np.eye(4); S[1, 1] = scale_y
    T1 = trimesh.transformations.translation_matrix([0, -ymin, 0])
    M = np.linalg.inv(T1) @ S @ T1
    new_verts = trimesh.transformations.transform_points(mesh.vertices, M)
    return trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)


def drill_hole(mesh, center_xyz, radius, axis='x', ax_range=None, subdivide=1):
    """挖圆孔: 顶点径向投影到圆柱面, 删除内部面."""
    m = mesh
    for _ in range(subdivide):
        m = m.subdivide()
    if axis == 'x':
        ax_idx = 0; p1, p2 = center_xyz[1], center_xyz[2]
    elif axis == 'y':
        ax_idx = 1; p1, p2 = center_xyz[0], center_xyz[2]
    else:
        ax_idx = 2; p1, p2 = center_xyz[0], center_xyz[1]
    verts = m.vertices.copy()
    if axis == 'x':
        d = np.sqrt((verts[:, 1] - p1) ** 2 + (verts[:, 2] - p2) ** 2)
    elif axis == 'y':
        d = np.sqrt((verts[:, 0] - p1) ** 2 + (verts[:, 2] - p2) ** 2)
    else:
        d = np.sqrt((verts[:, 0] - p1) ** 2 + (verts[:, 1] - p2) ** 2)
    band = (d >= radius - 0.5) & (d <= radius + 0.5)
    bi = np.where(band)[0]
    if axis == 'x':
        verts[bi, 1] = p1 + (verts[bi, 1] - p1) * radius / d[bi]
        verts[bi, 2] = p2 + (verts[bi, 2] - p2) * radius / d[bi]
    elif axis == 'y':
        verts[bi, 0] = p1 + (verts[bi, 0] - p1) * radius / d[bi]
        verts[bi, 2] = p2 + (verts[bi, 2] - p2) * radius / d[bi]
    else:
        verts[bi, 0] = p1 + (verts[bi, 0] - p1) * radius / d[bi]
        verts[bi, 1] = p2 + (verts[bi, 1] - p2) * radius / d[bi]
    m.vertices = verts
    faces = m.faces
    centroids = verts[faces].mean(axis=1)
    if axis == 'x':
        d2 = np.sqrt((centroids[:, 1] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    elif axis == 'y':
        d2 = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    else:
        d2 = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 1] - p2) ** 2)
    keep = d2 >= radius
    if ax_range:
        ax_in = (centroids[:, ax_idx] >= ax_range[0]) & (centroids[:, ax_idx] <= ax_range[1])
        keep = keep | ~ax_in
    return trimesh.Trimesh(vertices=verts, faces=faces[keep], process=True)


os.chdir(os.path.dirname(os.path.abspath(__file__)))
back = trimesh.load('back-orig.stl')
front = trimesh.load('front-orig.stl')
back_h = add_height(back, 5.0)
front_h = add_height(front, 5.0)
# 1 次细分 (4x面数, 文件比v4小4倍) + 顶点径向投影
back_d = drill_hole(back_h, (-12, -10, 2), 3.0, axis='x', ax_range=(-16, -8), subdivide=1)
back_d.export('back-mod.stl')
front_h.export('front-mod.stl')
print(f'back-mod: {len(back_d.faces)} faces')
print('已保存: back-mod.stl, front-mod.stl')
