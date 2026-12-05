"""渲染新 back-mod.stl, 检查新长方形 #1 (Z 顶边=14)"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
for fp in [r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\msyh.ttf', r'C:\Windows\Fonts\simhei.ttf']:
    try: font_manager.fontManager.addfont(fp); break
    except: pass
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

m = trimesh.load('back-mod.stl')
v = m.vertices; f = m.faces
print(f'back-mod bounds: {m.bounds}')
print(f'faces: {len(f)}')

# 从 +Y 方向看 XZ 平面(看长方形孔的"正面"): 相机沿 +Y, 朝 -Y
# 因为长方形沿 X 轴, 截面在 YZ 平面. 从 +Y 看 = 看 YZ 平面投影
fig, axes = plt.subplots(1, 2, figsize=(16, 7))

# (A) 从 +Y 方向看 XZ 平面 (看到长方形孔的正面/截面)
ax = axes[0]
ax.set_aspect('equal')
ax.set_title('(A) 从 +Y 看 (X-Z 投影), 看到 #1 长方形孔的正面', fontsize=11)
# 画外壳线框 (XZ)
step = max(1, len(f) // 3000)
for i in range(0, len(f), step):
    tri = v[f[i]][:, [0,2]]  # X, Z
    ax.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
            [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.3, alpha=0.4)
# 标记预期新长方形位置
new_rect = dict(x=[-17, -7], z=[12.1, 13.9])  # 新 #1 (ax_range -17~-7, Z [12.1,13.9])
ax.add_patch(plt.Rectangle((new_rect['x'][0], new_rect['z'][0]),
                            new_rect['x'][1]-new_rect['x'][0],
                            new_rect['z'][1]-new_rect['z'][0],
                            fill=False, edgecolor='red', lw=2.5, label='新 #1 预期位置'))
ax.text(-12, 14.5, '新 #1 长方形 (9.5×1.8)\nX[-17,-7], Z顶边=14, 距顶 3mm',
        color='red', fontsize=10, ha='center', weight='bold')
ax.set_xlabel('X'); ax.set_ylabel('Z')
ax.set_xlim(-33, -9); ax.set_ylim(-1, 18)
ax.axhline(14, color='red', lw=0.5, ls='--', alpha=0.5, label='Z=14 (距顶 3mm)')
ax.axhline(17, color='gray', lw=0.3, ls=':', label='Z=17 模型顶')
ax.legend(fontsize=9); ax.grid(True, alpha=0.2)

# (B) 从 +Z 俯视 XY (看底面长方形位置)
ax2 = axes[1]
ax2.set_aspect('equal')
ax2.set_title('(B) 俯视图 (+Z 俯视, X-Y)', fontsize=11)
for i in range(0, len(f), step):
    tri = v[f[i]][:, :2]
    ax2.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
             [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.3, alpha=0.4)
# 找 Z 在 [12.1, 13.9] 范围内的顶点 (新长方形应该在 Z 顶端附近)
new_rect_z_mask = (v[:,2] >= 12.1) & (v[:,2] <= 13.9)
new_v_xy = v[new_rect_z_mask][:, :2]
if len(new_v_xy) > 0:
    ax2.plot(new_v_xy[:,0], new_v_xy[:,1], 'r.', markersize=2, alpha=0.5, label=f'Z[12.1,13.9] 顶点 ({len(new_v_xy)}个)')
ax2.axvline(-17, color='red', lw=1, ls='--', alpha=0.5, label='X=-17 (新 #1 左)')
ax2.axvline(-7, color='red', lw=1, ls='--', alpha=0.5, label='X=-7 (新 #1 右)')
ax2.set_xlabel('X'); ax2.set_ylabel('Y')
ax2.set_xlim(-33, -9); ax2.set_ylim(-18, 23)
ax2.legend(fontsize=9); ax2.grid(True, alpha=0.2)

plt.tight_layout()
plt.savefig('schematic-v6.png', dpi=110)
print('保存: schematic-v6.png')

# 验证: 直接统计被挖掉的面在 Z 顶端附近 (新 #1 区域)
print('\n直接验证新长方形 #1 区域 (X[-17,-7], Y[-20.35,-3.25], Z[12.1,13.9]):')
new_hole = ((v[:,0] >= -17) & (v[:,0] <= -7) &
            (v[:,1] >= -20.35) & (v[:,1] <= -3.25) &
            (v[:,2] >= 12.1) & (v[:,2] <= 13.9))
print(f'  该区域顶点: {new_hole.sum()}')
# 检查面: 是否有面心在区域外的"边界环"(说明孔被挖出来了)
cents = v[f].mean(axis=1)
new_hole_faces = ((cents[:,0] >= -17) & (cents[:,0] <= -7) &
                   (cents[:,1] >= -20.35) & (cents[:,1] <= -3.25) &
                   (cents[:,2] >= 12.1) & (cents[:,2] <= 13.9))
print(f'  该区域内剩余面: {new_hole_faces.sum()}')
hole_faces_outside = ((cents[:,0] < -17) | (cents[:,0] > -7) |
                      (cents[:,1] < -20.35) | (cents[:,1] > -3.25) |
                      (cents[:,2] < 12.1) | (cents[:,2] > 13.9))
print(f'  区域外面心数 (剩余): {hole_faces_outside.sum()}')