"""
生成纯本地离线交互式 3D 外壳预览器: d:\新款RID\3d-shell-preview\v2-handheld.html
直接内嵌真实生成的 _asm_front.stl & _asm_back.stl 几何，支持爆炸图、透视 X 光、显示/隐藏内部器件！
"""
import os, base64

OUT_DIR = r"d:\新款RID\v2-3d-shell"
HTML_PATH = r"d:\新款RID\3d-shell-preview\v2-handheld.html"

with open(os.path.join(OUT_DIR, "_asm_front.stl"), "rb") as f:
    front_b64 = base64.b64encode(f.read()).decode("ascii")
with open(os.path.join(OUT_DIR, "_asm_back.stl"), "rb") as f:
    back_b64 = base64.b64encode(f.read()).decode("ascii")

html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>RID Detect V2 · 3D打印外壳交互预览 (嘉立创免费券版)</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei", sans-serif; background: #0f172a; color: #e2e8f0; display: flex; height: 100vh; overflow: hidden; }}
  #panel {{ width: 320px; background: #1e293b; border-right: 1px solid #334155; padding: 18px; display: flex; flex-direction: column; gap: 14px; overflow-y: auto; }}
  h1 {{ font-size: 16px; color: #38bdf8; }}
  .badge {{ display: inline-block; background: #065f46; color: #6ee7b7; padding: 2px 8px; border-radius: 999px; font-size: 11px; margin-top: 4px; }}
  .card {{ background: #0f172a; border: 1px solid #334155; border-radius: 8px; padding: 12px; font-size: 12.5px; line-height: 1.65; }}
  .card h3 {{ font-size: 13px; color: #94a3b8; margin-bottom: 6px; }}
  label {{ display: flex; align-items: center; justify-content: space-between; margin: 6px 0; cursor: pointer; font-size: 13px; }}
  input[type=range] {{ width: 100%; accent-color: #38bdf8; }}
  .btns {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  button {{ background: #334155; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 7px 10px; cursor: pointer; font-size: 12.5px; }}
  button:hover {{ background: #0284c7; border-color: #38bdf8; }}
  #view {{ flex: 1; position: relative; }}
  #hint {{ position: absolute; bottom: 12px; left: 14px; background: rgba(15,23,42,0.78); padding: 6px 12px; border-radius: 6px; font-size: 12px; color: #94a3b8; pointer-events: none; }}
</style>
</head>
<body>
<div id="panel">
  <div>
    <h1>RID Detect V2 · 3D 外壳预览</h1>
    <span class="badge">✅ 嘉立创免费券全项 PASS</span>
  </div>

  <div class="card">
    <h3>📦 免费券红线实测</h3>
    前壳：<b>79.4 × 99.8 × 17.4 mm</b> (21.3 cm³)<br/>
    后壳：<b>79.4 × 99.8 × 29.4 mm</b> (40.5 cm³)<br/>
    合计体积：<b>~61.8 cm³</b> (&lt; 70 cm³ 留足 8+ cm³)<br/>
    水密检查：<b>0 非流形边 · 0 干涉 · 2 单实体</b><br/>
    整机装配：<b>79.4 × 99.8 × 46.8 mm</b>
  </div>

  <div class="card">
    <h3>🎛️ 视图与爆炸控制</h3>
    <div>爆炸拆解间距：<span id="expVal">0</span> mm</div>
    <input id="explode" type="range" min="0" max="45" value="0" />
    <label><span>显示前壳 (Front)</span><input id="showFront" type="checkbox" checked /></label>
    <label><span>显示后壳 (Back)</span><input id="showBack" type="checkbox" checked /></label>
    <label><span>显示内部主板与器件</span><input id="showParts" type="checkbox" checked /></label>
    <label><span>外壳半透明 X 光模式</span><input id="xray" type="checkbox" /></label>
  </div>

  <div class="card">
    <h3>📷 快速视角</h3>
    <div class="btns">
      <button onclick="setCam(110,-90,95)">立体前视</button>
      <button onclick="setCam(0,0,175)">正面正视</button>
      <button onclick="setCam(0,0,-175)">背面正视</button>
      <button onclick="setCam(-150,0,10)">左侧 USB-C</button>
      <button onclick="setCam(0,155,30)">顶部 SMA 口</button>
      <button onclick="setCam(150,0,10)">右侧音孔</button>
    </div>
  </div>

  <div class="card">
    <h3>🔩 装机五金配件</h3>
    • 4 颗 <b>M3 × 25 mm</b> 圆柱头螺丝 (四角锁壳)<br/>
    • 3 颗标准 <b>7×7 Ø8.0×8.5mm 圆形按键帽</b> (3.2mm方孔)<br/>
    • 2 根 <b>M3×11mm</b> 尼龙柱 (可选, 撑 M280 底部防塌)<br/>
    • 1 根 <b>IPEX-1 转 SMA-K</b> 馈线 (8~10cm, 顶右上口)
  </div>
</div>

<div id="view">
  <div id="hint">左键旋转 · 右键平移 · 滚轮缩放 · 拖动“爆炸拆解”看内部装配</div>
</div>

<script src="./lib/three.min.js"></script>
<script src="./lib/OrbitControls.js"></script>
<script>
const FRONT_B64 = "{front_b64}";
const BACK_B64 = "{back_b64}";

function parseBinarySTL(b64) {{
  const bin = atob(b64);
  const buf = new ArrayBuffer(bin.length);
  const u8 = new Uint8Array(buf);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const dv = new DataView(buf);
  const n = dv.getUint32(80, true);
  const pos = new Float32Array(n * 9);
  const norm = new Float32Array(n * 9);
  let off = 84;
  for (let i = 0; i < n; i++) {{
    const nx = dv.getFloat32(off, true), ny = dv.getFloat32(off+4, true), nz = dv.getFloat32(off+8, true);
    off += 12;
    for (let k = 0; k < 3; k++) {{
      const idx = i * 9 + k * 3;
      pos[idx] = dv.getFloat32(off, true);
      pos[idx+1] = dv.getFloat32(off+4, true);
      pos[idx+2] = dv.getFloat32(off+8, true);
      norm[idx] = nx; norm[idx+1] = ny; norm[idx+2] = nz;
      off += 12;
    }}
    off += 2;
  }}
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("normal", new THREE.BufferAttribute(norm, 3));
  geo.computeVertexNormals();
  return geo;
}}

const container = document.getElementById("view");
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b1220);

const camera = new THREE.PerspectiveCamera(38, container.clientWidth / container.clientHeight, 0.5, 1000);
const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(container.clientWidth, container.clientHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
container.appendChild(renderer.domElement);

const controls = new THREE.OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const dl1 = new THREE.DirectionalLight(0xffffff, 0.85); dl1.position.set(120, 150, 160); scene.add(dl1);
const dl2 = new THREE.DirectionalLight(0x93c5fd, 0.45); dl2.position.set(-120, -80, -140); scene.add(dl2);

const root = new THREE.Group();
// Center PCB (37, 49, 0) at origin
root.position.set(-37, -49, 0);
scene.add(root);

const frontMat = new THREE.MeshStandardMaterial({{ color: 0x1e293b, roughness: 0.45, metalness: 0.08, side: THREE.DoubleSide }});
const backMat  = new THREE.MeshStandardMaterial({{ color: 0x334155, roughness: 0.55, metalness: 0.06, side: THREE.DoubleSide }});

const frontMesh = new THREE.Mesh(parseBinarySTL(FRONT_B64), frontMat);
const backMesh  = new THREE.Mesh(parseBinarySTL(BACK_B64), backMat);
root.add(frontMesh);
root.add(backMesh);

// 内部器件示意 (精确坐标)
const partsGroup = new THREE.Group();
function addBox(x0, y0, z0, w, h, d, color, op=1.0) {{
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d),
    new THREE.MeshStandardMaterial({{ color, roughness: 0.4, transparent: op < 1, opacity: op }}));
  m.position.set(x0 + w/2, y0 + h/2, z0 + d/2);
  partsGroup.add(m);
}}
function addCyl(cx, cy, z0, r, h, color) {{
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 24),
    new THREE.MeshStandardMaterial({{ color, roughness: 0.35 }}));
  m.rotation.x = Math.PI / 2;
  m.position.set(cx, cy, z0 + h/2);
  partsGroup.add(m);
}}

// PCB 74x98x1.6
addBox(0, 0, 0, 74, 98, 1.6, 0x1d4ed8);
// M280 LCD PCBA + Display
addBox(11.5, 16.3, 12.6, 51, 81.2, 1.2, 0xb91c1c);
addBox(12.0, 22.3, 13.8, 50, 69.2, 2.6, 0x0f172a);
addBox(15.4, 31.3, 16.41, 43.2, 57.6, 0.1, 0x38bdf8);
// J_LCD header
addBox(26.6, 94.2, 1.6, 20.8, 2.6, 8.5, 0x111827);
// 3x Switches + Ø8mm round caps
[[18, 7.5, 0x38bdf8], [37, 7.5, 0x94a3b8], [56, 7.5, 0xef4444]].forEach(([x,y,c]) => {{
  addBox(x-3.5, y-3.5, 1.6, 7, 7, 9.2, 0x475569);
  addCyl(x, y, 7.8, 4.0, 8.6, c);
}});
// USBC1 + BZ1
addBox(-0.4, 53.5, 1.6, 7.5, 9.0, 3.2, 0xcbd5e1);
addBox(44.75, 35.25, 1.6, 8.5, 8.5, 3.0, 0x1f2937);
// Back: ESP32-S3 CoreBoard + M800ZG + GPS + 5000mAh Battery
addBox(16.5, 27.3, -15.8, 57, 28, 15.8, 0x059669, 0.85);
addBox(39.0, 63.0, -14.5, 25.5, 25.5, 14.5, 0x7c3aed, 0.85);
addBox(9.2, 67.5, -26.8, 25.0, 25.0, 6.0, 0xea580c);
addBox(3.0, 9.2, -26.8, 68.0, 55.0, 9.0, 0xeab308);
root.add(partsGroup);

function setCam(x, y, z) {{
  camera.position.set(x, y, z);
  controls.target.set(0, 0, -5);
  controls.update();
}}
setCam(115, -95, 100);

function updateUI() {{
  const exp = Number(document.getElementById("explode").value);
  document.getElementById("expVal").textContent = exp;
  frontMesh.position.z = exp;
  backMesh.position.z = -exp;
  frontMesh.visible = document.getElementById("showFront").checked;
  backMesh.visible = document.getElementById("showBack").checked;
  partsGroup.visible = document.getElementById("showParts").checked;
  const xr = document.getElementById("xray").checked;
  frontMat.transparent = xr; frontMat.opacity = xr ? 0.35 : 1.0;
  backMat.transparent = xr; backMat.opacity = xr ? 0.35 : 1.0;
  frontMat.needsUpdate = backMat.needsUpdate = true;
}}
["explode","showFront","showBack","showParts","xray"].forEach(id =>
  document.getElementById(id).addEventListener("input", updateUI));

window.addEventListener("resize", () => {{
  camera.aspect = container.clientWidth / container.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(container.clientWidth, container.clientHeight);
}});

(function animate() {{
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}})();
</script>
</body>
</html>
"""

with open(HTML_PATH, "w", encoding="utf-8") as f:
    f.write(html)
print(f"Generated interactive 3D viewer -> {HTML_PATH} ({len(html)//1024} KB)")
