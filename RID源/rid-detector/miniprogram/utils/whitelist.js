// utils/whitelist.js - 白名单管理(本地存储)
// 白名单无人机: 加入后不再报警(哪怕超高>120m), 实时列表/地图/记录页显示"白名单"标签
// 存储: wx.storage key = 'rid_whitelist' = [{sn, model, note, ts}...] 上限 MAX
// 匹配: 按 SN 精确匹配(大疆序列号唯一)

const KEY = 'rid_whitelist'
const MAX = 50

// 读取白名单数组
function getWhitelist() {
  const list = wx.getStorageSync(KEY) || []
  return Array.isArray(list) ? list : []
}

// 判断某 SN 是否在白名单
function isWhitelisted(sn) {
  if (!sn) return false
  const s = String(sn).trim().toUpperCase()
  if (!s) return false
  return getWhitelist().some((w) => String(w.sn || '').trim().toUpperCase() === s)
}

// 加入白名单(按 SN, 去重); 可附带机型/备注
function addWhitelist(sn, model, note) {
  if (!sn) return false
  const s = String(sn).trim().toUpperCase()
  if (!s) return false
  const list = getWhitelist()
  if (list.some((w) => String(w.sn || '').trim().toUpperCase() === s)) return true  // 已存在
  list.unshift({ sn: s, model: model || '', note: note || '', ts: Date.now() })
  if (list.length > MAX) list.length = MAX
  wx.setStorageSync(KEY, list)
  return true
}

// 取消白名单(按 SN)
function removeWhitelist(sn) {
  if (!sn) return
  const s = String(sn).trim().toUpperCase()
  const list = getWhitelist().filter((w) => String(w.sn || '').trim().toUpperCase() !== s)
  wx.setStorageSync(KEY, list)
}

// 切换: 返回切换后的状态(true=已加入, false=已移除)
function toggleWhitelist(sn, model, note) {
  if (isWhitelisted(sn)) { removeWhitelist(sn); return false }
  addWhitelist(sn, model, note)
  return true
}

module.exports = { getWhitelist, isWhitelisted, addWhitelist, removeWhitelist, toggleWhitelist, KEY, MAX }
