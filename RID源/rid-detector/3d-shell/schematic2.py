"""从底面仰视渲染 back-mod.stl 的开口边界 (XY 投影, 匹配用户截图角度)"""
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
for fp in [r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\msyh.ttf', r'C:\Windows\Fonts\simhei.ttf']:
    try:
        font_manager.fontManager.addfont(fp); break
    except: pass
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

m = trimesh.load('back-mod.stl')
outlines = m.outline()
# bounds: X[-32,-10] Y[-17,22] Z[-0.26,17]
# 用户图: 看到长方体的"底/侧面", 两个长方形开口 + 右侧小方块 + 顶部两凸起
# 试两个视角: (A) 底面仰视(-Z 看 +Z), (B) 侧面正视(+Y 看 -Y, 即从前方看)

fig, axes = plt.subplots(1, 2, figsize=(16, 7))

# === A: 底面正视图 (仰视, 相机在 -Z, 朝 +Z 看) ===
ax = axes[0]
ax.set_aspect('equal')
ax.set_title('(A) 底面正视图 (仰视, -Z 看底面)', fontsize=12)
# 画外壳底面轮廓 (Z≈0 的面投影到 XY)
verts = m.vertices
faces = m.faces
# 找 Z 接近 -0.26 或 0 的面 (底面)
for f in faces:
    z_mean = verts[f, 2].mean()
    if z_mean < 0.5:  # 底面附近
        poly = verts[f][:, :2]  # XY
        ax.fill(poly[[0,1,2,0], 0], poly[[0,1,2,0], 1], color='lightgray', alpha=0.5)
# 画所有 >10 点开口边界
ents_with_id = [(i+1, e) for i,e in enumerate(outlines.entities) if len(e.points) >= 10]
cmap = plt.cm.tab10
for idx, (eid, e) in enumerate(ents_with_id):
    pts = m.vertices[e.points][:, :2]
    color = cmap(idx % 10)
    ax.plot(np.r_[pts[:,0], pts[0,0]], np.r_[pts[:,1], pts[0,1]], '-', color=color, lw=2.5, label=f'#{eid} {len(e.points)}点')
    # 标中心
    c = pts.mean(axis=0)
    ax.plot(c[0], c[1], 'o', color=color, markersize=10)
    ax.annotate(f'#{eid}', (c[0], c[1]), xytext=(8, 8), textcoords='offset points', fontsize=11, color=color, weight='bold')
ax.set_xlabel('X'); ax.set_ylabel('Y')
ax.legend(loc='upper right', fontsize=9)
ax.set_xlim(-33, -9); ax.set_ylim(-18, 23)
ax.axhline(0, color='gray', lw=0.3, ls='--'); ax.axvline(0, color='gray', lw=0.3, ls='--')
ax.grid(True, alpha=0.2)

# === B: 模型线框俯视图 (从 +Z 上方俯视, 辅助理解) ===
ax2 = axes[1]
ax2.set_aspect('equal')
ax2.set_title('(B) 俯视图 (+Z 俯视, 底面在 Z=0 那一面朝上)', fontsize=12)
# 画所有面线框 (降采样)
step = max(1, len(faces) // 3000)
for i in range(0, len(faces), step):
    tri = verts[faces[i]][:, :2]
    ax2.plot([tri[0,0], tri[1,0], tri[2,0], tri[0,0]],
             [tri[0,1], tri[1,1], tri[2,1], tri[0,1]], 'b-', lw=0.2, alpha=0.5)
for idx, (eid, e) in enumerate(ents_with_id):
    pts = m.vertices[e.points][:, :2]
    color = cmap(idx % 10)
    ax2.plot(np.r_[pts[:,0], pts[0,0]], np.r_[pts[:,1], pts[0,1]], '-', color=color, lw=2.5, label=f'#{eid}')
    c = pts.mean(axis=0)
    ax2.plot(c[0], c[1], 'o', color=color, markersize=10)
    ax2.annotate(f'#{eid}', (c[0], c[1]), xytext=(8, 8), textcoords='offset points', fontsize=11, color=color, weight='bold')
ax2.set_xlabel('X'); ax2.set_ylabel('Y')
ax2.set_xlim(-33, -9); ax2.set_ylim(-18, 23)
ax2.axhline(0, color='gray', lw=0.3, ls='--'); ax2.axvline(0, color='gray', lw=0.3, ls='--')
ax2.grid(True, alpha=0.2)

plt.tight_layout()
plt.savefig('schematic-bottom.png', dpi=110)
print('保存: schematic-bottom.png')
print('\nZ 高度统计 (确认开口在 Z 哪个面):')
for idx, (eid, e) in enumerate(ents_with_id):
    pts3d = m.vertices[e.points]
    z_min = pts3d[:,2].min(); z_max = pts3d[:,2].max()
    print(f'#{eid}: Z[{z_min:.1f},{z_max:.1f}]  顶点数 {len(e.points)}')
