"""检查 back-mod.stl 开口详情 (无渲染依赖)"""
import trimesh
import numpy as np
m = trimesh.load('back-mod.stl')
print(f'faces: {len(m.faces)}')
print(f'bounds: {m.bounds}')

outlines = m.outline()
print(f'\n所有开口 (>10 点):')
for i, e in enumerate(outlines.entities):
    if len(e.points) < 10:
        continue
    pts = m.vertices[e.points]
    c = pts.mean(axis=0)
    sz = pts.max(axis=0) - pts.min(axis=0)
    print(f'#{i+1}: 中心 XYZ({c[0]:6.1f},{c[1]:6.1f},{c[2]:5.1f}) 尺寸XYZ({sz[0]:5.1f}x{sz[1]:5.1f}x{sz[2]:4.1f}) 顶点数 {len(e.points)}')

