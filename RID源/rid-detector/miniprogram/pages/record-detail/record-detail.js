// pages/record-detail/record-detail.js - 侦测记录详情
const proto = require('../../utils/protocol')
const wl = require('../../utils/whitelist')

const ID_TYPE_NAMES = { 1: '序列号', 2: '注册号', 3: 'UTM UUID', 4: '特定会话' }
const SRC_NAMES = { wifi: 'WiFi', ble: '蓝牙', demo: '模拟' }

function fmtTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts * 1000)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${p(d.getFullYear())}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function c6(v) {
  const n = Number(v)
  return isFinite(n) ? n.toFixed(6) : '-'
}

Page({
  data: {
    d: null,
    notFound: false,
    wlOn: false        // 本架次 SN 是否在白名单
  },

  onLoad(options) {
    const key = decodeURIComponent(options.key || '')
    const rec = (proto.getRecords() || []).find((r) => r.key === key)
    if (!rec) {
      this.setData({ notFound: true })
      return
    }
    this._sn = rec.id || ''   // 记住原始 SN(白名单切换/复制用)
    const maxAltN = Number(rec.maxAlt)
    const altN = Number(rec.alt)
    const spdN = Number(rec.spd)
    this.setData({
      wlOn: wl.isWhitelisted(rec.id),
      d: {
        model: rec.model || proto.uaTypeName(rec.ua_type),
        id: rec.id || '-',
        mac: rec.mac || '-',
        src: SRC_NAMES[rec.src] || rec.src || '-',
        firstSeen: fmtTime(rec.firstSeen || rec.ts),
        lastSeen: fmtTime(rec.lastSeen || rec.ts),
        maxAlt: isFinite(maxAltN) ? (maxAltN > 0 ? Math.round(maxAltN) + ' m' : '--') : '--',
        alt: isFinite(altN) ? (altN > 0 ? Math.round(altN) + ' m' : '--') : '--',
        spd: isFinite(spdN) ? (spdN > 0 ? Math.round(spdN) + ' m/s' : '--') : '--',
        dist: this.fmtDist(rec.dist),
        dur: this.fmtDur(rec.lastSeen, rec.firstSeen),
        lat: c6(rec.lat),
        lon: c6(rec.lon),
        opLat: c6(rec.op_lat),
        opLon: c6(rec.op_lon),
        rssi: (rec.rssi === undefined || rec.rssi === null || rec.rssi === '') ? '-' : rec.rssi + ' dBm',
        idType: ID_TYPE_NAMES[rec.id_type] || '-',
        uaType: proto.uaTypeName(rec.ua_type),
        hot: isFinite(maxAltN) && maxAltN > 120
      }
    })
  },

  // 白名单切换(本架次 SN): 点击加入 → 再点取消
  onToggleWl() {
    if (!this._sn) { wx.showToast({ title: '该记录无 SN', icon: 'none' }); return }
    const on = wl.toggleWhitelist(this._sn, (this.data.d || {}).model || '')
    this.setData({ wlOn: on })
    wx.showToast({ title: on ? '已加入白名单' : '已取消白名单', icon: 'success' })
  },

  // 一键复制 SN 到剪贴板(完整 SN, 避免手动长按选中不全)
  onCopySn() {
    if (!this._sn) { wx.showToast({ title: '该记录无 SN', icon: 'none' }); return }
    wx.setClipboardData({
      data: this._sn,
      success: () => wx.showToast({ title: 'SN 已复制', icon: 'success' })
    })
  },

  fmtDist(d) {
    const n = Number(d)
    if (!isFinite(n) || n <= 0) return '--'
    return n >= 1000 ? (n / 1000).toFixed(2) + ' km' : Math.round(n) + ' m'
  },

  // 飞行时长: 结束时间 - 首次发现时间
  fmtDur(last, first) {
    const s = Math.max(0, (Number(last) || 0) - (Number(first) || 0))
    if (!s) return '-'
    const h = Math.floor(s / 3600)
    const m = Math.floor((s % 3600) / 60)
    const sec = s % 60
    if (h > 0) return `${h}时${m}分${sec}秒`
    if (m > 0) return `${m}分${sec}秒`
    return `${sec}秒`
  }
})
