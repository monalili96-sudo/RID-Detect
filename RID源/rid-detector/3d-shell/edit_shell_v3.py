"""RID H589 外壳编辑 v3（修正版）
1. 加高 5mm：只缩放 Y 轴（scale_matrix 传 [1, sy, 1]，不能传标量！标量=三维均匀缩放会拉宽 X/Z）
2. 挖 6mm SMA 圆孔：网格细分 → 面心在圆柱内删除（稀疏网格也能命中）

修复 v2 的 bug：
- v2 用 scale_matrix(标量) 导致 X/Z 被同时缩放 1.147 倍（壳被拉宽拉厚）
- 挖孔 0 命中：网格太稀疏，大三角面面心不在圆柱内 → 先 subdivide 再删
"""
import trimesh
import numpy as np

# ---------- 1. 加高 5mm（只缩 Y，锚定 ymin） ----------
def add_height(mesh, dy):
    """沿 Y 方向加高 dy：scale = [1, (h+dy)/h, 1]，以 Y 最小值为锚"""
    b = mesh.bounds
    ymin = b[0][1]
    h = b[1][1] - ymin
    if h <= 0:
        return mesh
    scale_y = (h + dy) / h
    # 关键：只缩 Y！用 numpy 直接构造 [1, sy, 1, 1] 对角矩阵
    # （scale_matrix 传标量=三维均匀缩放，传列表不支持——必须手写矩阵）
    S = np.eye(4)
    S[1, 1] = scale_y
    # 正确做法：平移 -ymin → 缩放 → 平移 +ymin（锚定底部不动）
    T1 = trimesh.transformations.translation_matrix([0, -ymin, 0])
    M = np.linalg.inv(T1) @ S @ T1
    new_verts = trimesh.transformations.transform_points(mesh.vertices, M)
    return trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)

# ---------- 2. 挖孔：细分 + 面心在圆柱内删除 ----------
def drill_hole(mesh, center_xyz, radius, axis='x', ax_range=None):
    """挖圆柱孔。
    axis='x': 圆柱沿 X 轴，center_xyz=(cx, cy, cz)，孔在 YZ 平面半径 radius
    ax_range=(min,max): 圆柱沿轴的覆盖范围（限制只穿透一侧壁面，避免贯穿整个零件）
    做法：细分网格 → 删除面心到轴线距离 < radius 且 轴向坐标在 ax_range 内的面
    """
    m = mesh.subdivide()  # 1 次细分，把大三角面切成 4 个，提高命中率
    if axis == 'x':
        ax_val = center_xyz[0]
        p1, p2 = center_xyz[1], center_xyz[2]
        ax_idx = 0
    elif axis == 'y':
        ax_val = center_xyz[1]
        p1, p2 = center_xyz[0], center_xyz[2]
        ax_idx = 1
    else:  # z
        ax_val = center_xyz[2]
        p1, p2 = center_xyz[0], center_xyz[1]
        ax_idx = 2
    faces = m.faces
    verts = m.vertices
    # 面心
    centroids = verts[faces].mean(axis=1)
    # 圆柱方向投影面距离判定
    if axis == 'x':
        d = np.sqrt((centroids[:, 1] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    elif axis == 'y':
        d = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 2] - p2) ** 2)
    else:
        d = np.sqrt((centroids[:, 0] - p1) ** 2 + (centroids[:, 1] - p2) ** 2)
    # 核心逻辑: 删除 = (YZ 距离 < radius) AND (轴向坐标在 ax_range 内)
    # 两条件必须同时满足(AND),不是 OR
    delete_mask = d < radius
    if ax_range:
        ax_in = (centroids[:, ax_idx] >= ax_range[0]) & (centroids[:, ax_idx] <= ax_range[1])
        delete_mask = delete_mask & ax_in
    keep = ~delete_mask
    new_faces = faces[keep]
    return trimesh.Trimesh(vertices=verts, faces=new_faces, process=True)

# ==================== 主流程 ====================
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))

back = trimesh.load('back-orig.stl')
front = trimesh.load('front-orig.stl')

print(f'back-orig:  bounds X[{back.bounds[0][0]:.2f},{back.bounds[1][0]:.2f}] '
      f'Y[{back.bounds[0][1]:.2f},{back.bounds[1][1]:.2f}] '
      f'Z[{back.bounds[0][2]:.2f},{back.bounds[1][2]:.2f}]')
print(f'front-orig: bounds X[{front.bounds[0][0]:.2f},{front.bounds[1][0]:.2f}] '
      f'Y[{front.bounds[0][1]:.2f},{front.bounds[1][1]:.2f}] '
      f'Z[{front.bounds[0][2]:.2f},{front.bounds[1][2]:.2f}]')

# 1) 加高 5mm（只缩 Y）
back_h = add_height(back, 5.0)
front_h = add_height(front, 5.0)
print('\n[1] 加高 5mm：')
print(f'  back  新 bounds X[{back_h.bounds[0][0]:.2f},{back_h.bounds[1][0]:.2f}] '
      f'Y[{back_h.bounds[0][1]:.2f},{back_h.bounds[1][1]:.2f}] '
      f'Z[{back_h.bounds[0][2]:.2f},{back_h.bounds[1][2]:.2f}]')
print(f'  front 新 bounds X[{front_h.bounds[0][0]:.2f},{front_h.bounds[1][0]:.2f}] '
      f'Y[{front_h.bounds[0][1]:.2f},{front_h.bounds[1][1]:.2f}] '
      f'Z[{front_h.bounds[0][2]:.2f},{front_h.bounds[1][2]:.2f}]')

# 2) 挖 SMA 孔：back 左下角（X 负方向 = 左侧壁）
#    用户红圈位置：左下角；孔从 X 方向（侧壁）穿入
#    孔中心：X 取左壁内侧（back X 范围 [-32,-10]，左壁面在 X=-32）
#            Y 取距底边 7mm：Y=-10（实测此位置有 442 面命中）；Z=2（靠近底面有连续壁面）
#    圆柱只覆盖 X[-34,-28]：穿透左壁壁厚(~4mm)，不贯穿整个零件
print('\n[2] back 左下角挖 SMA 孔 (沿 X 穿透左壁, 中心 Y=-10, Z=2, r=3=6mm)：')
back_d = drill_hole(back_h, (-31, -10, 2), 3.0, axis='x', ax_range=(-34, -28))
print(f'  back 挖孔后: {len(back_d.faces)} faces（细分+删除，移除 {len(back_h.faces)} → {len(back_d.faces)}）')

# 保存
back_d.export('back-mod.stl')
front_h.export('front-mod.stl')
print('\n已保存: back-mod.stl, front-mod.stl')

# 渲染多视角预览
scene = trimesh.Scene()
back_d.visual.face_colors = [120, 120, 220, 255]
front_h.visual.face_colors = [220, 120, 120, 255]
scene.add_geometry(back_d)
scene.add_geometry(front_h)
for name, angles in [
    ('top', [0, 0, 0]),
    ('side_y', [np.pi / 2, 0, 0]),
    ('iso', [np.pi / 6, np.pi / 4, 0]),
]:
    s2 = scene.copy()
    s2.camera_transform = trimesh.transformations.euler_matrix(*angles)
    try:
        png = s2.save_image(resolution=[800, 600])
        with open(f'preview-mod-{name}.png', 'wb') as f:
            f.write(png)
        print(f'预览: preview-mod-{name}.png')
    except Exception as e:
        print(f'预览失败 {name}: {e}')

print('\n完成')
