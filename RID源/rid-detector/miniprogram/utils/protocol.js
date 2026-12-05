// utils/protocol.js
// 数据协议: 设备按行输出 JSON(每行一条目标或一条状态)
//   {"t":"d", mac, rssi, id, id_type, ua_type, lat, lon, alt, spd, dir, op_lat, op_lon, op_alt, src, ts}
//   {"t":"s", state, ch, rssi, uptime}
// 本文件负责解析、合并去重、过期清理, 以及模拟数据生成(无硬件自测)

const pmc = require('./pmc_db')   // PMC 机型识别表(SN 第 5-8 位 → 大疆型号)

const STALE_MS = 60000 // 目标超过 60 秒未更新才视为离线(轨迹/列表保留 1 分钟)
const HISTORY_MAX = 80 // 每个目标保留的轨迹点数(80 点 @1.5s ≈ 2 分钟轨迹)
const RECORDS_KEY = 'rid_records' // 过往侦测记录存储键
const MAX_RECORDS = 200

// 解析一行 JSON, 返回目标对象或 null
// t=d 实时目标 | t=r 固件历史架次记录 | t=sn 设备序列号回显 | t=histclear 清空回显
function parseLine(line) {
  if (!line || line.length < 8) return null
  try {
    const obj = JSON.parse(line)
    if (obj.t === 'd' || obj.t === 'r' || obj.t === 'sn' || obj.t === 'histclear') return obj
    return null
  } catch (e) {
    return null
  }
}

// 合并目标到全局 map; key 优先用 mac, 兜底用 id
// 注意: 此函数不直接调 saveRecord —— map.js refresh 已处理"新出现/消失"的落盘.
// 之前版本每 10 秒节流也调 saveRecord, 导致实时数据持续延长 lastSeen 到当前时刻,
// 出现 "16:18→23:41" 7h+ 假时长. 改为: 只更新内存, 不落盘; 让 refresh 检测"消失"时
// 一次性落盘, endTime=lastUpdate(飞机最后广播时刻 = 真正结束时间)
function mergeTarget(map, t) {
  const key = (t.mac && t.mac !== '00:00:00:00:00:00') ? t.mac : (t.id || 'unknown')
  map[key] = Object.assign({}, map[key] || {}, t, { key: key, lastUpdate: Date.now() })
  return key
}

// 清理过期目标, 返回剩余数量
function pruneTargets(map) {
  const now = Date.now()
  Object.keys(map).forEach((k) => {
    if (now - (map[k].lastUpdate || 0) > STALE_MS) delete map[k]
  })
  return Object.keys(map).length
}

// 模拟数据: 以当前定位为中心, 生成几台"假无人机"用于无硬件自测
function generateDemoTargets(loc) {
  const base = loc && loc.latitude ? loc : { latitude: 31.2304, longitude: 121.4737 }
  const out = {}
  const demos = [
    { id: 'DEMO-DJI-0004', lat: 0.0018, lon: 0.0022, alt: 180, spd: 6.5, dir: 45, rssi: -52, ua: 'DJI Mini 4 Pro' },  // 超高测试机(>120m, 防区附近)
    { id: 'DEMO-DJI-0001', lat: 0.0032, lon: 0.0045, alt: 120, spd: 8.2, dir: 270, rssi: -58, ua: 'DJI Mavic 3' },
    { id: 'DEMO-DJI-0002', lat: -0.0028, lon: 0.0012, alt: 85, spd: 12.0, dir: 90, rssi: -66, ua: 'DJI Air 3' },
    { id: 'DEMO-CUS-0003', lat: 0.0011, lon: -0.0040, alt: 60, spd: 4.5, dir: 180, rssi: -72, ua: '自定义机型' }
  ]
  demos.forEach((d, i) => {
    const key = 'demo-' + i
    out[key] = {
      key: key,
      mac: 'aa:bb:cc:00:00:0' + i,
      id: d.id,
      ua: d.ua,          // 机型名(之前漏了, 导致显示"未知机型")
      ua_type: d.ua_type,
      rssi: d.rssi,
      lat: base.latitude + d.lat,
      lon: base.longitude + d.lon,
      alt: d.alt,
      spd: d.spd,
      dir: d.dir,
      op_lat: base.latitude + d.lat * 0.6,
      op_lon: base.longitude + d.lon * 0.6,
      src: 'demo',
      ts: Math.floor(Date.now() / 1000),
      lastUpdate: Date.now()
    }
  })
  return out
}

// 两点球面距离(米)
function haversineM(lat1, lon1, lat2, lon2) {
  const R = 6371000
  const rad = Math.PI / 180
  const dLat = (lat2 - lat1) * rad
  const dLon = (lon2 - lon1) * rad
  const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) * Math.sin(dLon / 2)
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

// 轨迹点收集: 遍历目标表, 位置变化超过阈值(~2m)或时间间隔超 2s 才追加
// history: key -> [{latitude, longitude, ts}...]
// 同时累计飞行距离 t.dist(米): 位置变化 ≥2m 才累加(过滤定位抖动)
function trackHistory(history, targets) {
  if (!history) history = {}
  const now = Date.now()
  Object.keys(targets || {}).forEach((k) => {
    const t = targets[k]
    if (!t || (!t.lat && !t.lon)) return
    // 累计飞行距离
    if (t._prevLat !== undefined && t._prevLon !== undefined) {
      const d = haversineM(t._prevLat, t._prevLon, t.lat, t.lon)
      if (d >= 2) t.dist = (t.dist || 0) + d
    }
    t._prevLat = t.lat
    t._prevLon = t.lon
    if (!history[k]) history[k] = []
    const arr = history[k]
    const last = arr[arr.length - 1]
    if (last) {
      const dLat = Math.abs(t.lat - last.latitude)
      const dLon = Math.abs(t.lon - last.longitude)
      const dT = now - (last.ts || 0)
      if (dLat < 0.00002 && dLon < 0.00002 && dT < 2000) return
    }
    arr.push({ latitude: t.lat, longitude: t.lon, ts: now })
    if (arr.length > HISTORY_MAX) arr.shift()
  })
  return history
}

// 机型名映射 (UAType → 中文)
function uaTypeName(ua) {
  switch (ua) {
    case 1: return '固定翼'
    case 2: return '多旋翼'      // F3411 定义 Helicopter/Multiroter, 消费级几乎都是多旋翼
    case 3: return '陀螺机'
    case 4: return '垂直起降'
    case 5: return '飞艇'
    default: return '未知机型'
  }
}

// ============ 侦测记录 = 架次模型 ============
// 记录单位是"架次"而非"飞机": 同机(MAC/ID)两次信号间隔超过该值(ms) → 新架次, 独立记录
// (用户定义: 从起飞到信号丢失, 超过 10 分钟再出现算新架次; ≤10 分钟视为同一架次继续)
const FLIGHT_GAP_MS = 10 * 60 * 1000

// 把目标落盘为一条实时数据记录(架次模型): R_ 前缀 key
// 实时数据与 hist 来源记录严格分离:
//   - 实时数据 key: R_<macKey>_<nowSec>  → 按 10 分钟规则分架次
//   - hist 来源 key: H_<macKey>_<first>   → 完全独立, 不与实时合并
// 这样做:
//   1) 飞机持续广播时, 实时记录 lastSeen 不会被持续延长到当前(只在消失时一次性落盘)
//   2) hist 下发不复盖已有记录(去重), 也不与实时记录合并
//   3) 用户可以清晰区分"我的实时数据"和"设备里同步来的历史数据"
let s_recordListener = null   // 记录变化监听(记录页实时刷新用)
function setRecordListener(fn) { s_recordListener = fn }

function buildRec(t, nowSec, macKey) {
  return {
    macKey: macKey,                       // 归属机器(架次分组依据, 不用于记录 key)
    id: t.id || '',
    mac: t.mac || '',
    model: t.ua || pmc.pmcModel(t.id) || uaTypeName(t.ua_type),
    ua_type: t.ua_type,
    id_type: t.id_type,
    alt: Number(t.alt) || 0,
    maxAlt: Number(t.maxAlt) || Number(t.alt) || 0,
    lat: t.lat, lon: t.lon,
    op_lat: t.op_lat, op_lon: t.op_lon,
    rssi: t.rssi,
    spd: t.spd,
    dir: t.dir,
    dist: Number(t.dist) || 0,
    src: t.src || '',
    ts: nowSec,
    lastSeen: nowSec
  }
}

function saveRecord(t, opts) {
  if (!t) return
  opts = opts || {}
  const nowSec = Math.floor(Date.now() / 1000)
  // endTime: 默认 nowSec(实时数据写入时刻);
  // "目标消失保存"场景传 lastUpdate(目标最后一次更新时间), 避免 lastSeen 被推到当前秒导致时间叠加
  const endTime = opts.endTime ? Math.floor(opts.endTime / 1000) : nowSec
  const macKey = (t.mac && t.mac !== '00:00:00:00:00:00') ? t.mac : (t.id || 'unknown')
  const records = wx.getStorageSync(RECORDS_KEY) || []

  // 找"实时数据"最近一条架次(只匹配 R_ 前缀, 跳过 H_ hist 来源记录)
  let idx = -1
  for (let i = 0; i < records.length; i++) {
    const r = records[i]
    if (!r.key || r.key.indexOf('R_') !== 0) continue   // H_ hist 来源跳过, 不参与合并
    if ((r.macKey || r.mac) === macKey) { idx = i; break }
  }

  let rec = null
  if (idx >= 0) {
    const old = records[idx]
    const gap = endTime - (old.lastSeen || 0)
    if (gap <= 0) {
      // 时间倒退或相同(旧数据覆盖新记录): 跳过, 不破坏已有记录
      return
    }
    if (gap <= FLIGHT_GAP_MS) {
      // 同一架次: 保留原 key/firstSeen, 刷新结束时间/最大高度/最后位置
      rec = buildRec(t, nowSec, macKey)
      rec.key = old.key
      rec.firstSeen = old.firstSeen || endTime
      rec.lastSeen = endTime
      rec.maxAlt = Math.max(old.maxAlt || 0, rec.maxAlt || 0)
      rec.fromRealTime = true
      records[idx] = rec
    }
  }
  if (!rec) {
    // 同机无 R 记录 或 间隔超过 10 分钟 → 新架次, R_ 前缀独立记录
    rec = buildRec(t, nowSec, macKey)
    rec.firstSeen = endTime
    rec.lastSeen = endTime
    rec.key = 'R_' + macKey + '_' + endTime   // 架次 key = R_机器_起始时间(避免与 hist key 冲突)
    rec.fromRealTime = true
    records.unshift(rec)
  }
  if (records.length > MAX_RECORDS) records.length = MAX_RECORDS
  try {
    wx.setStorageSync(RECORDS_KEY, records)
  } catch (e) {
    console.error('[record] storage 写入失败(可能已满):', e)
    try {
      records.splice(Math.floor(records.length / 2))
      wx.setStorageSync(RECORDS_KEY, records)
    } catch (e2) {
      console.error('[record] 裁剪后仍写入失败:', e2)
    }
  }
  if (s_recordListener) { try { s_recordListener() } catch (e) {} }
}

function getRecords() {
  return wx.getStorageSync(RECORDS_KEY) || []
}

// 固件历史架次记录(t=r)合并进记录 storage: 按 key 去重, 保留更完整的数据
// (固件 key = mac_firstSeen, 与本地 saveRecord 生成的 key 规则一致)
// 固件历史架次记录(t=r)合并进记录 storage: H_ 前缀 key, 与实时数据严格分离
// (用户规则: "从侦测器里同步到小程序里的侦测数据, 全部算单独的架次, 不和原来的数据做任何的同步")
// 实现:
//   - 每条 hist 都有独立 key (H_<macKey>_<first>), 不与 R_ 实时记录合并
//   - 同 H_ key 已存在 → 跳过 (去重, 不更新不覆盖)
//   - 新 H_ key → 新增一条独立架次
function mergeHistRecord(r) {
  if (!r) return
  const nowSec = Math.floor(Date.now() / 1000)
  const records = wx.getStorageSync(RECORDS_KEY) || []
  const macKey = (r.mac && r.mac !== '00:00:00:00:00:00') ? r.mac : ((r.key || '').split('_')[0] || 'unknown')
  const rawFirst = Number(r.first)
  const rawLast = Number(r.last)
  const first = (rawFirst > 1000000000) ? rawFirst : 0   // 0 = 无效
  const last = (rawLast > 1000000000) ? rawLast : 0
  // hist key 加 H_ 前缀 (与 R_ 实时记录严格分离, 不会 key 冲突导致覆盖)
  const histBase = r.key || (macKey + '_' + (first || nowSec))
  const key = 'H_' + histBase
  // 已存在同 H_ key → 跳过 (去重, 不复盖已有 hist 记录)
  if (records.some((x) => x.key === key)) return
  const rec = {
    key: key,
    macKey: macKey,
    fromHist: true,                 // 标记: 来自设备 hist 下发
    id: r.id || '',
    mac: r.mac || '',
    model: r.model || pmc.pmcModel(r.id) || uaTypeName(r.ua_type),
    ua_type: r.ua_type,
    id_type: r.id_type,
    alt: Number(r.alt) || 0,
    maxAlt: Number(r.max_alt) || 0,
    lat: r.lat, lon: r.lon,
    op_lat: r.op_lat, op_lon: r.op_lon,
    rssi: r.rssi,
    spd: r.spd,
    dist: Number(r.dist) || 0,
    src: r.src || '',
    firstSeen: first || nowSec,
    lastSeen: last || nowSec,
    ts: nowSec
  }
  // 按 lastSeen 倒序插入 (新 → 旧)
  const insIdx = records.findIndex((x) => (x.lastSeen || 0) < (last || nowSec))
  if (insIdx < 0) records.push(rec)
  else records.splice(insIdx, 0, rec)
  if (records.length > MAX_RECORDS) records.length = MAX_RECORDS
  try {
    wx.setStorageSync(RECORDS_KEY, records)
  } catch (e) {
    console.error('[record] hist 写入失败(可能已满):', e)
    try {
      records.splice(Math.floor(records.length / 2))
      wx.setStorageSync(RECORDS_KEY, records)
    } catch (e2) {
      console.error('[record] hist 裁剪后仍写入失败:', e2)
    }
  }
  if (s_recordListener) { try { s_recordListener() } catch (e) {} }
}

// 当天侦测记录总数(按记录的 firstSeen 判断是否今天)
function todayCount() {
  const records = getRecords()
  const now = new Date()
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000
  return records.filter((r) => (r.firstSeen || r.ts || 0) >= todayStart).length
}

function clearRecords() {
  wx.removeStorageSync(RECORDS_KEY)
}

module.exports = {
  parseLine, mergeTarget, pruneTargets, generateDemoTargets, trackHistory,
  saveRecord, getRecords, todayCount, clearRecords, uaTypeName,
  setRecordListener, mergeHistRecord,
  STALE_MS, HISTORY_MAX
}
