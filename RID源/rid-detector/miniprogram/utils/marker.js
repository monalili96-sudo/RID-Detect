// utils/marker.js - 动态生成带序列号的地图标记图标
// 无人机: 彩色圆形底 + 白色四旋翼(俯视图) + 正下方白色序号徽标
// 飞手:   彩色圆形底 + 白色双天线遥控器 + 正下方白色序号徽标(与对应无人机同号同色)
// 10 种预置色循环(用户确认), OffscreenCanvas 绘制并缓存

const COLORS = [
  '#2563EB', // 1 蓝
  '#DC2626', // 2 红
  '#16A34A', // 3 绿
  '#EA580C', // 4 橙
  '#7C3AED', // 5 紫
  '#0891B2', // 6 青
  '#CA8A04', // 7 黄
  '#DB2777', // 8 粉
  '#65A30D', // 9 柠绿
  '#0F766E'  // 10 深青
]

const cache = {} // 'drone_1' -> tempFilePath

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

// 四旋翼无人机(俯视图): 中央机身 + 4 条机臂 + 4 个旋翼环
function drawDrone(ctx, cx, cy) {
  ctx.lineCap = 'round'
  // 4 条机臂(白色粗线)
  ctx.strokeStyle = '#FFFFFF'
  ctx.lineWidth = 3.5
  ctx.beginPath()
  ctx.moveTo(cx - 4, cy - 3); ctx.lineTo(cx - 13, cy - 12)
  ctx.moveTo(cx + 4, cy - 3); ctx.lineTo(cx + 13, cy - 12)
  ctx.moveTo(cx - 4, cy + 3); ctx.lineTo(cx - 13, cy + 12)
  ctx.moveTo(cx + 4, cy + 3); ctx.lineTo(cx + 13, cy + 12)
  ctx.stroke()
  // 4 个旋翼环
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.arc(cx - 13, cy - 13, 8, 0, Math.PI * 2)
  ctx.arc(cx + 13, cy - 13, 8, 0, Math.PI * 2)
  ctx.arc(cx - 13, cy + 13, 8, 0, Math.PI * 2)
  ctx.arc(cx + 13, cy + 13, 8, 0, Math.PI * 2)
  ctx.stroke()
  // 中央机身
  ctx.fillStyle = '#FFFFFF'
  roundRect(ctx, cx - 6.5, cy - 4.5, 13, 9, 4)
  ctx.fill()
}

// 小遥控器(双天线)
function drawRemote(ctx, cx, cy) {
  ctx.lineCap = 'round'
  // 两根天线(左右各一)
  ctx.strokeStyle = '#FFFFFF'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.moveTo(cx - 10, cy - 9)
  ctx.lineTo(cx - 17, cy - 22)
  ctx.moveTo(cx + 10, cy - 9)
  ctx.lineTo(cx + 17, cy - 22)
  ctx.stroke()
  // 主体(白色圆角矩形)
  ctx.fillStyle = '#FFFFFF'
  roundRect(ctx, cx - 16, cy - 11, 32, 22, 6)
  ctx.fill()
  // 屏幕(白色小条)
  ctx.fillStyle = '#FFFFFF'
  roundRect(ctx, cx - 6, cy - 7, 12, 3.5, 1.5)
  ctx.fill()
  // 两个摇杆(白色)
  ctx.beginPath()
  ctx.arc(cx - 7, cy + 3, 3.5, 0, Math.PI * 2)
  ctx.arc(cx + 7, cy + 3, 3.5, 0, Math.PI * 2)
  ctx.fill()
}

// 生成单个图标, 返回临时文件路径(缓存)
function makeIcon(type, num) {
  return new Promise((resolve) => {
    const key = type + '_' + num
    if (cache[key]) return resolve(cache[key])

    const color = COLORS[(num - 1) % COLORS.length] // 1->蓝, 11->蓝 循环
    const canvas = wx.createOffscreenCanvas({ type: '2d', width: 88, height: 88 })
    const ctx = canvas.getContext('2d')

    // 彩色圆形底 + 白色描边
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(40, 44, 38, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = '#FFFFFF'
    ctx.lineWidth = 3
    ctx.beginPath()
    ctx.arc(40, 44, 38, 0, Math.PI * 2)
    ctx.stroke()

    // 形状(四旋翼/遥控器): 无人机上移3px, 遥控器放大0.9倍, 给底部序号徽标留空间
    ctx.save()
    if (type === 'drone') {
      ctx.translate(40, 39)
      ctx.scale(0.8, 0.8)
      drawDrone(ctx, 0, 0)
    } else {
      ctx.translate(40, 44)
      ctx.scale(1.0, 1.0)   // 遥控器: 0.9 基础上放大 1.1 倍 → 1.0
      drawRemote(ctx, 0, 0)
    }
    ctx.restore()

    // 正下方白色圆形徽标 + 彩色序号(在圆内下缘)
    ctx.fillStyle = '#FFFFFF'
    ctx.beginPath()
    ctx.arc(40, 70, 9.5, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = color
    ctx.font = 'bold 13px sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(String(num), 40, 70)

    // 导出为临时文件
    wx.canvasToTempFilePath({
      canvas: canvas,
      x: 0, y: 0, width: 88, height: 88,
      destWidth: 88, destHeight: 88,
      fileType: 'png',
      success: (res) => {
        cache[key] = res.tempFilePath
        resolve(res.tempFilePath)
      },
      fail: () => resolve('') // 失败返回空, 标记不显示图标
    })
  })
}

// 批量生成序列号 1..N 的无人机/飞手图标
async function ensureIcons(seqs) {
  const result = { drone: {}, pilot: {} }
  for (let i = 0; i < seqs.length; i++) {
    const n = seqs[i]
    result.drone[n] = await makeIcon('drone', n)
    result.pilot[n] = await makeIcon('pilot', n)
  }
  return result
}

// 轨迹点小圆点图标(10 色, 缓存): 轨迹渲染用 markers 点串(绕开 polyline 渲染 bug)
// 圆点画在画布正中央 (12,12): 配合 marker anchor=(0.5,0.5) 时圆点中心=经纬度=图标正中间
// (即使 anchor 字段被基础库忽略, 10px 显示下圆点中心离底部锚点仅 5px, 视觉也基本居中)
const dotCache = {}
function makeDot(color) {
  return new Promise((resolve) => {
    if (dotCache[color]) return resolve(dotCache[color])
    const canvas = wx.createOffscreenCanvas({ type: '2d', width: 24, height: 24 })
    const ctx = canvas.getContext('2d')
    // 实心圆: 中心 (12,12), 半径 6; 白色细描边
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(12, 12, 6, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = '#FFFFFF'
    ctx.lineWidth = 1.5
    ctx.beginPath()
    ctx.arc(12, 12, 5, 0, Math.PI * 2)
    ctx.stroke()
    wx.canvasToTempFilePath({
      canvas: canvas,
      success: (res) => { dotCache[color] = res.tempFilePath; resolve(res.tempFilePath) },
      fail: () => resolve('')
    })
  })
}

module.exports = { ensureIcons, makeDot, COLORS }
