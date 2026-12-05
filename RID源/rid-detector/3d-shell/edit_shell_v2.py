"""RID H589 外壳编辑 v2
1. 加高 5mm (Y 方向等比缩放, 底部不动, 支撑结构自动等比例加高)
2. 在 back 左下角挖 6mm SMA 圆孔 (用粗暴面心删除法, 不需要水密网格)

V2 修复:
- 移除卡扣柱凸 (造成前盖左下不对称凸起)
- 用简单的面心删除法挖孔 (不需要 watertight, 适合临时安装)
"""
import trimesh
import numpy as np

# ---------- 1. 加高 5mm (Y 方向等比缩放) ----------
def add_height(mesh, dy):
    """沿 Y 方向加高 dy: scale = (1, (h+dy)/h, 1) 以 Y 最小值为锚"""
    b = mesh.bounds
    ymin = b[0][1]
    h = b[1][1] - ymin
    if h <= 0:
        return mesh
    scale_y = (h + dy) / h
    T1 = trimesh.transformations.translation_matrix([0, -ymin, 0])
    S = trimesh.transformations.scale_matrix(scale_y, origin=[0, 0, 0])
    T2 = trimesh.transformations.translation_matrix([0, ymin, 0])
    M = T2 @ S @ T1
    new_verts = trimesh.transformations.transform_points(mesh.vertices, M)
    return trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)

# ---------- 2. 手动挖孔 (面心在圆柱内就删, 不需要水密) ----------
def drill_hole(mesh, center, radius, axis, direction='-'):
    """粗暴挖孔: 移除面心在圆柱内的所有面
    axis: 'x' / 'y' / 'z' - 圆柱轴向
    direction: '-' 只删除该轴的负方向侧 (避免穿整个零件)
    """
    m = mesh.copy()
    cx, cy, cz = center
    to_remove = []
    for i, face in enumerate(m.faces):
        verts = m.vertices[face]
        centroid = verts.mean(axis=0)
        # 跳过不在该侧的内部面 (避免误删对面的面)
        if axis == 'x':
            if direction == '-' and centroid[0] > cx + 0.5:
                continue
            if direction == '+' and centroid[0] < cx - 0.5:
                continue
            d2 = (centroid[1] - cy) ** 2 + (centroid[2] - cz) ** 2
        elif axis == 'y':
            if direction == '-' and centroid[1] > cy + 0.5:
                continue
            if direction == '+' and centroid[1] < cy - 0.5:
                continue
            d2 = (centroid[0] - cx) ** 2 + (centroid[2] - cz) ** 2
        else:  # 'z'
            if direction == '-' and centroid[2] > cz + 0.5:
                continue
            if direction == '+' and centroid[2] < cz - 0.5:
                continue
            d2 = (centroid[0] - cx) ** 2 + (centroid[1] - cy) ** 2
        if d2 < radius ** 2:
            to_remove.append(i)
    new_faces = np.delete(m.faces, to_remove, axis=0)
    return trimesh.Trimesh(vertices=m.vertices.copy(), faces=new_faces)

# ==================== 主流程 ====================
back = trimesh.load('back-orig.stl')
front = trimesh.load('front-orig.stl')

print(f'back-orig:  {len(back.faces)} faces,  bounds: {back.bounds}')
print(f'front-orig: {len(front.faces)} faces, bounds: {front.bounds}')

# 1) 加高 5mm (Y 等比缩放, 底部不动)
back_h = add_height(back, 5.0)
front_h = add_height(front, 5.0)
print(f'\n[1] 加高 5mm:')
print(f'  back  新 Y 范围: [{back_h.bounds[0][1]:.2f}, {back_h.bounds[1][1]:.2f}] (原 17.00)')
print(f'  front 新 Y 范围: [{front_h.bounds[0][1]:.2f}, {front_h.bounds[1][1]:.2f}] (原 17.50)')

# 2) 在 back 左下角挖 6mm SMA 圆孔
#    back 加高后边界: X[-32, -10], Y[-17, 17], Z[0, 17]
#    "左下角" 选 X=-32 墙面 (左壁), 在 Y=-10 (距底 7mm) Z=8 (距 Z=0 底面 8mm) 开孔
#    6mm 直径 = radius 3
print(f'\n[2] back 左下角挖 SMA 孔 (X=-32 墙面, Y=-10, Z=8, r=3, 沿 -X 方向穿):')
back_d = drill_hole(back_h, (-32, -10, 8), 3.0, 'x', '-')
print(f'  back 挖孔后: {len(back_d.faces)} faces (移除 {len(back_h.faces) - len(back_d.faces)} 面)')

# 保存
back_d.export('back-mod.stl')
front_h.export('front-mod.stl')
print('\n保存: back-mod.stl, front-mod.stl')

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
