"""找前壁的开口内壁面 (法线朝 +Y/±X, Y 接近 -22)"""
import trimesh
import numpy as np
from collections import Counter

m = trimesh.load(r'C:\Users\lee\Desktop\rid建模\front3.stl')
v = m.vertices; f = m.faces
normals = m.face_normals
cents = v[f].mean(axis=1)

# 开口内壁特征: 法线朝 +Y(开口下沿底面) 或 ±X(左右内沿), Y 在 [-22, -20] 范围
inner_mask = (cents[:, 1] > -22) & (cents[:, 1] < -20) & (
    (normals[:, 1] > 0.5) |  # 开口下沿
    (normals[:, 0] > 0.5) |  # 开口左内沿
    (normals[:, 0] < -0.5)   # 开口右内沿
)
print(f'开口内壁面候选: {inner_mask.sum()}')
inner = cents[inner_mask]
inner_n = normals[inner_mask]
print(f'  X 范围: [{inner[:,0].min():.1f}, {inner[:,0].max():.1f}]')
print(f'  Y 范围: [{inner[:,1].min():.2f}, {inner[:,1].max():.2f}]')
print(f'  Z 范围: [{inner[:,2].min():.1f}, {inner[:,2].max():.1f}]')

# 按法线方向分组, 每组代表一个开口的内壁
# +Y 法线 = 开口下沿(底面): X 范围 = 开口 X 范围, Z 范围 = 开口底沿 Z
# ±X 法线 = 开口左右内沿: Y 范围 = 开口 Y 范围(深度), Z 范围 = 开口 Z 范围
print('\n--- +Y 法线 (开口下沿底面) ---')
p_mask = (inner_n[:, 1] > 0.5)
p_inner = inner[p_mask]
print(f'  面数: {p_mask.sum()}')
if p_mask.sum() > 0:
    print(f'  X 范围: [{p_inner[:,0].min():.1f}, {p_inner[:,0].max():.1f}]')
    print(f'  Z 范围: [{p_inner[:,2].min():.1f}, {p_inner[:,2].max():.1f}]')
    # 找 X 集群
    xs = sorted(p_inner[:, 0])
    # 用 0.5 间距找间隙
    groups = []
    cur = [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] < 0.5:
            cur.append(x)
        else:
            groups.append(cur)
            cur = [x]
    groups.append(cur)
    for g in groups:
        z_in_g = p_inner[np.isin(p_inner[:, 0], g), 2]
        print(f'  X 集群 [{g[0]:.1f}, {g[-1]:.1f}] 宽={g[-1]-g[0]:.1f}, 包含 Z {sorted(set(z_in_g.round(1)))[:5]}...')

print('\n--- ±X 法线 (开口左右内沿) ---')
x_mask = (np.abs(inner_n[:, 0]) > 0.5)
x_inner = inner[x_mask]
print(f'  面数: {x_mask.sum()}')
if x_mask.sum() > 0:
    print(f'  Y 范围: [{x_inner[:,1].min():.2f}, {x_inner[:,1].max():.2f}]')
    print(f'  Z 范围: [{x_inner[:,2].min():.1f}, {x_inner[:,2].max():.1f}]')

# 找两个长方形开口 - 用 Y 方向分箱(开口深度方向)
print('\n--- 按 Y 区间找前壁开口 (Y=[-22,-19] 范围内) ---')
y_bins = np.arange(-22, -18, 1.0)
for i in range(len(y_bins)-1):
    mask = (inner[:, 1] >= y_bins[i]) & (inner[:, 1] < y_bins[i+1])
    if mask.sum() > 5:
        sub = inner[mask]
        sub_n = inner_n[mask]
        x_range = (sub[:, 0].min(), sub[:, 0].max())
        z_range = (sub[:, 2].min(), sub[:, 2].max())
        nx = sub_n[:, 0]
        ny = sub_n[:, 1]
        print(f'  Y[{y_bins[i]:.0f},{y_bins[i+1]:.0f}]: {mask.sum()} 面, X{x_range[0]:.1f}-{x_range[1]:.1f} Z{z_range[0]:.1f}-{z_range[1]:.1f} 法线 +Y={np.sum(ny>0.5)}, +X={np.sum(nx>0.5)}, -X={np.sum(nx<-0.5)}')
