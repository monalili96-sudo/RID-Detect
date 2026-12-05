// pages/whitelist/whitelist.js - 白名单管理
const wl = require('../../utils/whitelist')

Page({
  data: {
    list: [],
    inputSn: ''
  },

  onShow() {
    this.load()
  },

  load() {
    const list = wl.getWhitelist()
    // 显示格式: 时间 → 日期
    const fmt = list.map((w) => {
      const d = new Date(w.ts || 0)
      const p = (n) => (n < 10 ? '0' + n : '' + n)
      const time = w.ts ? `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}` : ''
      return Object.assign({}, w, { time })
    })
    this.setData({ list: fmt })
  },

  onInput(e) {
    this.setData({ inputSn: e.detail.value })
  },

  onAdd() {
    const sn = (this.data.inputSn || '').trim()
    if (!sn) { wx.showToast({ title: '请输入 SN', icon: 'none' }); return }
    if (sn.length < 8) { wx.showToast({ title: 'SN 长度异常', icon: 'none' }); return }
    if (wl.addWhitelist(sn)) {
      wx.showToast({ title: '已加入白名单', icon: 'success' })
      this.setData({ inputSn: '' })
      this.load()
    }
  },

  onRemove(e) {
    const sn = e.currentTarget.dataset.sn
    wl.removeWhitelist(sn)
    wx.showToast({ title: '已移除', icon: 'none' })
    this.load()
  }
})
