import trimesh, numpy as np
for name in ['back-orig', 'back-mod']:
    m = trimesh.load(f'C:/Users/lee/WorkBuddy/2026-08-11-15-57-32/rid-detector/3d-shell/{name}.stl')
    v = m.vertices
    b = m.bounds
    print(f'=== {name} ===')
    print(f'  X [{b[0][0]:.2f}, {b[1][0]:.2f}]  Y [{b[0][1]:.2f}, {b[1][1]:.2f}]  Z [{b[0][2]:.2f}, {b[1][2]:.2f}]')
    # 顶部区域顶点 (Y > ymax - 2)
    ymax = b[1][1]
    top_v = v[v[:,1] > ymax - 2.0]
    print(f'  top area (Y>{ymax-2:.2f}) vert count: {len(top_v)}')
    # Z 分布
    if len(top_v):
        zs = sorted(set(round(x,1) for x in top_v[:,2]))
        print(f'  top Z unique: {zs}')
    # X 分布: 在 X<-22.5 vs X>-22.5
    if len(top_v):
        left_mask = top_v[:,0] < -22.5
        right_mask = top_v[:,0] >= -22.5
        print(f'  left X<{-22.5}: {int(left_mask.sum())} verts Z[{top_v[left_mask,2].min():.2f},{top_v[left_mask,2].max():.2f}]')
        print(f'  right X>{-22.5}: {int(right_mask.sum())} verts Z[{top_v[right_mask,2].min():.2f},{top_v[right_mask,2].max():.2f}]')
