# -*- coding: utf-8 -*-
import trimesh
import numpy as np
import os

SHELL_DIR = r'C:/Users/lee/WorkBuddy/2026-08-11-15-57-32/rid-detector/3d-shell'

# ============= 1) 干净版 back-mod front-mod (仅加高, 撤 bump) =============
def add_height_y(mesh, dy):
    b = mesh.bounds
    ymin = b[0][1]; h = b[1][1] - ymin
    scale_y = (h + dy) / h
    v = mesh.vertices.copy().astype(float)
    v[:,1] = (v[:,1] - ymin) * scale_y + ymin
    return trimesh.Trimesh(vertices=v, faces=mesh.faces, process=True)

print('[1] 干净版加高(撤回 bump):')
for name in ['back', 'front']:
    m = trimesh.load(os.path.join(SHELL_DIR, f'{name}-orig.stl'))
    m2 = add_height_y(m, 5.0)
    m2.export(os.path.join(SHELL_DIR, f'{name}-mod.stl'))
    print(f'    {name}: H {(m.bounds[1][1]-m.bounds[0][1]):.1f} -> {(m2.bounds[1][1]-m2.bounds[0][1]):.1f} (X/Z 不变)')

# ============= 2) SMA 钻孔引导 (6mm 凸出圆柱 + 法兰底座) =============
print('\n[2] SMA 钻孔引导凸台:')
# 凸出圆柱: 内径 6mm, 外径 12mm (供手指捏住 + 6mm 钻头垂直进入)
# 高度 10mm (透出壳背面足够钻头进入)
# 底座法兰: 直径 18mm, 厚 1mm (贴 back 表面, 提高贴合稳定性)

inner_r = 3.0   # 6mm 内径
outer_r = 6.0   # 12mm 外径 (环形壁)
tower_h = 10.0  # 凸出高度
flange_r = 9.0  # 法兰半径
flange_h = 1.0  # 法兰厚度

# 凸台环 (内径 3, 外径 6, 高 10) - 中空管
tower = trimesh.creation.cylinder(radius=outer_r, height=tower_h, sections=48)
# 挖空内径: 用小 cylinder 的 difference
inner_cyl = trimesh.creation.cylinder(radius=inner_r, height=tower_h + 2, sections=48)
# tower 默认 Z=-5 ~ +5 (中心 0), 平移到 0 ~ +10
tower.apply_translation([0, 0, tower_h / 2])
tower = tower.difference(inner_cyl, engine='blender')

# 法兰盘 (半径 9, 厚 1)
flange = trimesh.creation.cylinder(radius=flange_r, height=flange_h, sections=48)
flange.apply_translation([0, 0, -flange_h / 2])  # 法兰在 Z=0 下方, 顶面贴 Z=0

# 合并
guide = trimesh.util.concatenate([flange, tower])

# 整体平移到 back 上 SMA 孔位 (X=-25, Y=-10, Z=0 法兰贴 back 底面)
guide.apply_translation([-25, -10, 0])

print(f'    凸台: 内径 {inner_r*2}mm, 外径 {outer_r*2}mm, 高 {tower_h}mm, 法兰 {flange_r*2}mm')
print(f'    位置: X=-25, Y=-10, Z=0 (贴 back 底面)')

guide.export(os.path.join(SHELL_DIR, 'sma-drill-guide.stl'))
print('    输出: sma-drill-guide.stl')

# 简化版: 直接打印一个 18x18 圆环 + 中心 6mm 钻头通道 (无凸台, 贴合在 back 表面)
# 已更新为凸出版, 钻头可直接套在凸出圆柱中, 更稳定
print('\n  ✅ 所有文件已重新生成, back-mod/front-mod 干净版 + sma-drill-guide 凸台版')
