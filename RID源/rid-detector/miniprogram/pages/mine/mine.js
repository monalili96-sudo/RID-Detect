// pages/mine/mine.js - 我的: 蓝牙连接设备 + 设备信息(序列号/备注名) + 登录占位 + 设备位置
const ble = require('../../utils/ble')
const proto = require('../../utils/protocol')
const wl = require('../../utils/whitelist')
const app = getApp()

Page({
  data: {
    state: 'idle',        // idle | searching | connecting | connected
    devices: [],
    userInfo: null,
    deviceLoc: null,
    deviceName: '',
    deviceSerial: '',     // 设备序列号(广播名/连接后查询)
    noteName: '',         // 备注名
    connected: false,
    zoneEnabled: false,   // 防区开关
    zoneRadius: 500,      // 防区半径 300-1000m
    alertSound: true,     // 超高提示音开关
    wlCount: 0,           // 白名单数量
    version: app.globalData.appVersion || '0.5.1',   // 单一来源: app.js globalData.appVersion
    showFireworks: false, // 彩蛋烟花
    showFwTitle: false    // 烟花播完后(无人点击)显示"潮鹰NO.1"艺术字
  },

  onShow() {
    const devLoc = wx.getStorageSync('deviceLoc') || app.globalData.deviceLoc
    app.globalData.deviceLoc = devLoc
    const notes = wx.getStorageSync('deviceNotes') || {}
    const devId = app.globalData.deviceId
    const noteName = (devId && notes[devId]) || ''   // 当前连接设备的备注名
    const userInfo = wx.getStorageSync('userInfo') || null
    const zoneRadius = Number(wx.getStorageSync('zoneRadius') || 0)
    const alertSound = wx.getStorageSync('alertSound') !== false
    this.setData({
      deviceLoc: devLoc,
      noteName: noteName,
      userInfo: userInfo,
      connected: app.globalData.connected,
      deviceName: app.globalData.deviceName || '',
      deviceSerial: wx.getStorageSync('deviceSerial') || app.globalData.deviceName || '',
      zoneEnabled: zoneRadius > 0,
      zoneRadius: zoneRadius > 0 ? zoneRadius : 500,
      alertSound: alertSound,
      wlCount: wl.getWhitelist().length
    })
  },

  // ---------- 白名单 ----------
  onOpenWhitelist() {
    wx.navigateTo({ url: '/pages/whitelist/whitelist' })
  },

  // ---------- 蓝牙连接 ----------
  startSearch() {
    this.setData({ state: 'searching', devices: [] })
    wx.showLoading({ title: '搜索设备...' })
    const notes = wx.getStorageSync('deviceNotes') || {}
    ble.startDiscovery((d) => {
      d.rawName = d.name                       // 保留原始广播名(作序列号)
      if (notes[d.deviceId]) d.name = notes[d.deviceId]   // 有备注名则优先显示备注名
      const list = this.data.devices
      if (!list.find((x) => x.deviceId === d.deviceId)) {
        list.push(d)
        this.setData({ devices: list })
      }
    }).then(() => {
      setTimeout(() => {
        ble.stopDiscovery()
        wx.hideLoading()
        this.setData({ state: 'idle' })
      }, 6000)
    }).catch((err) => {
      wx.hideLoading()
      this.setData({ state: 'idle' })
      wx.showModal({
        title: '蓝牙不可用',
        content: '请确认手机蓝牙已开启, 并允许微信使用蓝牙权限。' + (err.errMsg || ''),
        showCancel: false
      })
    })
  },

  connectDevice(e) {
    const id = e.currentTarget.dataset.id
    const dev = this.data.devices.find((d) => d.deviceId === id)
    if (!dev) return
    this.setData({ state: 'connecting' })
    wx.showLoading({ title: '连接中...' })
    ble.connect(id, (line) => this.onLine(line)).then((ch) => {
      app.globalData.connected = true
      app.globalData.deviceId = id
      app.globalData.deviceName = dev.name
      app.globalData.bleCh = { deviceId: id, serviceId: ch.serviceId, rx: ch.rx.uuid }  // 记录页"清空"联动发 histclear 用
      const notes = wx.getStorageSync('deviceNotes') || {}
      const noteName = notes[id] || ''               // 该设备已保存的备注名
      // 序列号: 先显示原始广播名(RID-Probe, 不用备注名——用户可能把备注名设成"测试一号机"),
      // 随后 sn 命令回显真实 SN 再更新
      this.setData({
        state: 'connected',
        connected: true,
        deviceName: dev.name,
        deviceSerial: dev.rawName || dev.name,
        noteName: noteName
      })
      wx.hideLoading()
      wx.showToast({ title: '已连接 ' + dev.name, icon: 'success' })
      // 自动校时: 把手机当前时间发给设备(设备无 RTC, 每次连接都校一次)
      ble.send(id, ch.serviceId, ch.rx.uuid, '{"cmd":"time","ts":' + Date.now() + '}')
        .catch((e) => console.error('[mine] 校时发送失败:', e))
      // 查询设备真实序列号(NVS 存储; 回显 t=sn → onLine 更新 deviceSerial)
      ble.send(id, ch.serviceId, ch.rx.uuid, '{"cmd":"sn"}')
        .catch((e) => console.error('[mine] 读SN失败:', e))
      // 请求设备历史架次记录(时间倒序回传, 合并进记录页)
      ble.send(id, ch.serviceId, ch.rx.uuid, '{"cmd":"hist"}')
        .catch((e) => console.error('[mine] hist 发送失败:', e))
      ble.send(id, ch.serviceId, ch.rx.uuid, '{"cmd":"status"}')
        .catch((e) => console.error('[mine] status 发送失败:', e))
    }).catch((err) => {
      wx.hideLoading()
      this.setData({ state: 'idle' })
      wx.showModal({ title: '连接失败', content: err.message || '请确认设备已开机且靠近手机', showCancel: false })
    })
  },

  onLine(line) {
    const t = proto.parseLine(line)
    app.globalData.lastMessage = line
    console.log('[line]', line.length + 'B →', t ? 't=' + t.t : 'parse=null')   // 诊断
    if (!t) return
    if (t.t === 'sn') {
      // 设备序列号回显 → 更新"我的"页显示(真实 SN, 取代广播名)
      if (t.sn) {
        this.setData({ deviceSerial: t.sn })
        wx.setStorageSync('deviceSerial', t.sn)
        app.globalData.deviceSerial = t.sn
      }
      return
    }
    if (t.t === 'histclear') {
      console.log('[mine] 固件历史已清空')
      return
    }
    if (t.t === 'r') proto.mergeHistRecord(t)   // 固件历史架次记录 → 记录页
    else proto.mergeTarget(app.globalData.targets, t)
  },

  disconnect() {
    // 强制清空设备列表 + 释放 BLE 资源(避免断开后再次点同一设备"连接失败",
    // 因为 devices 列表中设备已无 BLE 连接但 UI 仍显示可点)
    ble.disconnect(app.globalData.deviceId)
    app.globalData.connected = false
    app.globalData.deviceId = ''
    app.globalData.deviceName = ''
    app.globalData.deviceSerial = ''
    app.globalData.bleCh = null
    app.globalData.targets = {}   // 清空实时目标(断开后不在屏幕显示)
    this.setData({
      state: 'idle',
      connected: false,
      deviceName: '',
      deviceSerial: '',
      noteName: '',
      devices: []               // 关键: 清空搜索列表 → 下次必须重新搜索才能连
    })
    wx.showToast({ title: '已断开', icon: 'none' })
  },

  // ---------- 备注名 (按设备存储: deviceNotes = { deviceId: 备注名 }) ----------
  onNoteInput(e) {
    this.setData({ noteName: e.detail.value })
  },

  saveNote() {
    const id = app.globalData.deviceId
    const notes = wx.getStorageSync('deviceNotes') || {}
    if (id && this.data.noteName) notes[id] = this.data.noteName   // 存到该设备名下
    else if (id && !this.data.noteName) delete notes[id]           // 清空备注=删除
    wx.setStorageSync('deviceNotes', notes)
    wx.showToast({ title: '备注已保存', icon: 'success' })
    // 刷新搜索列表显示(若在列表中)
    const devices = this.data.devices.map((d) => {
      if (d.deviceId === id && this.data.noteName) d.name = this.data.noteName
      return d
    })
    this.setData({ devices })
  },

  // ---------- 登录占位 ----------
  onLogin() {
    wx.getUserProfile({
      desc: '用于显示用户信息',
      success: (res) => {
        this.setData({ userInfo: res.userInfo })
        wx.setStorageSync('userInfo', res.userInfo)
        wx.showToast({ title: '已保存本地用户信息', icon: 'none' })
      },
      fail: () => wx.showToast({ title: '已取消', icon: 'none' })
    })
  },

  onLogout() {
    this.setData({ userInfo: null })
    wx.removeStorageSync('userInfo')
    wx.showToast({ title: '已退出(本地)', icon: 'none' })
  },

  // ---------- 设备位置 ----------
  // 通知地图页: 侦测器位置变化 → 防区圈跟着侦测器走
  syncDeviceLocToMap() {
    const pages = getCurrentPages()
    const mapPage = pages.find((p) => p.route === 'pages/map/map')
    if (mapPage && typeof mapPage.onDeviceLocChanged === 'function') {
      mapPage.onDeviceLocChanged()
    }
  },

  onSetDeviceLoc() {
    wx.chooseLocation({
      success: (res) => {
        const loc = { latitude: res.latitude, longitude: res.longitude }
        app.globalData.deviceLoc = loc
        wx.setStorageSync('deviceLoc', loc)
        this.setData({ deviceLoc: loc })
        this.syncDeviceLocToMap()
        wx.showToast({ title: '设备位置已设置', icon: 'success' })
      },
      fail: () => {}
    })
  },

  onClearDeviceLoc() {
    app.globalData.deviceLoc = null
    wx.removeStorageSync('deviceLoc')
    this.setData({ deviceLoc: null })
    this.syncDeviceLocToMap()
    wx.showToast({ title: '已清除', icon: 'none' })
  },

  // ---------- 防区 (开关 + 半径 300-1000m) ----------
  // 拖动/开关时实时通知地图页更新防区圈
  syncZoneToMap(radius) {
    const pages = getCurrentPages()
    const mapPage = pages.find((p) => p.route === 'pages/map/map')
    if (mapPage && typeof mapPage.onZoneChanged === 'function') {
      mapPage.onZoneChanged(radius)
    }
  },

  onZoneToggle() {
    const enabled = !this.data.zoneEnabled
    this.setData({ zoneEnabled: enabled })
    // 关闭时存 0(地图不显示圈/不告警); 开启时存当前半径
    const radius = enabled ? this.data.zoneRadius : 0
    wx.setStorageSync('zoneRadius', radius)
    this.syncZoneToMap(radius)
    wx.showToast({ title: enabled ? '防区已开启' : '防区已关闭', icon: 'none' })
  },

  onZoneSlider(e) {
    const v = e.detail.value
    this.setData({ zoneRadius: v })
    if (this.data.zoneEnabled) {
      wx.setStorageSync('zoneRadius', v)
      this.syncZoneToMap(v)
    }
  },

  // ---------- 超高提示音开关 ----------
  onAlertSoundToggle() {
    const on = !this.data.alertSound
    this.setData({ alertSound: on })
    wx.setStorageSync('alertSound', on)
    wx.showToast({ title: on ? '提示音已开启' : '提示音已关闭', icon: 'none' })
  },

  // ---------- 彩蛋: 点 10 次版本号放烟花 ----------
  onVersionTap() {
    this._verTaps = (this._verTaps || 0) + 1
    if (this._verTaps >= 10) {
      this._verTaps = 0
      // 防误关: 触发后 1.2 秒内不允许点击关闭(避免连点版本号把烟花点掉)
      this._fwGuardUntil = Date.now() + 1200
      this.setData({ showFireworks: true })
      // setData 异步渲染, 等 canvas 节点就绪再启动动画
      wx.nextTick(() => this.startFireworks())
    }
  },

  closeFireworks() {
    // 触发后短时间内点击不关闭(防连点误关)
    if (this._fwGuardUntil && Date.now() < this._fwGuardUntil) return
    this._fwGuardUntil = 0
    // 停止标志: render 下一帧检测后不再继续 requestAnimationFrame(彻底停掉动画)
    this._fwStopped = true
    if (this._fwTimer) { clearTimeout(this._fwTimer); this._fwTimer = null }
    this.setData({ showFireworks: false, showFwTitle: false })
    // 必须用 canvas 节点的 cancelAnimationFrame 取消(全局 cancel 取消不了 Canvas 2D 的 RAF)
    if (this._fwCanvas && this._fwRaf) {
      this._fwCanvas.cancelAnimationFrame(this._fwRaf)
    }
    this._fwRaf = null
    if (this._fwCtx) { this._fwCtx.clearRect(0, 0, this._fwW, this._fwH) }
  },

  // Canvas 2D 烟花动画(requestAnimationFrame 驱动)
  startFireworks() {
    const query = this.createSelectorQuery()
    query.select('#fwCanvas').fields({ node: true, size: true }).exec((res) => {
      if (!res || !res[0] || !res[0].node) return
    const canvas = res[0].node
    const ctx = canvas.getContext('2d')
    const W = res[0].width
    const H = res[0].height
    const dpr = wx.getSystemInfoSync().pixelRatio || 2
    canvas.width = W * dpr
    canvas.height = H * dpr
    ctx.scale(dpr, dpr)
    this._fwW = W; this._fwH = H; this._fwCtx = ctx
    this._fwCanvas = canvas
    this._fwStopped = false

      const COLORS = ['#E24B4A', '#FFC94D', '#4ECDC4', '#3B82F6', '#DB2777', '#16A34A', '#EA580C', '#7C3AED']
      const rockets = []  // 上升的火箭
      const sparks = []   // 爆炸粒子
      let t = 0
      let last = Date.now()

      const spawnRocket = () => {
        rockets.push({
          x: 40 + Math.random() * (W - 80),
          y: H + 10,
          vy: -(5 + Math.random() * 4),
          targetY: 60 + Math.random() * H * 0.35,
          color: COLORS[Math.floor(Math.random() * COLORS.length)]
        })
      }

      const explode = (r) => {
        const n = 40 + Math.floor(Math.random() * 30)
        for (let i = 0; i < n; i++) {
          const ang = (Math.PI * 2 * i) / n + Math.random() * 0.2
          const sp = 2 + Math.random() * 4
          sparks.push({
            x: r.x, y: r.y,
            vx: Math.cos(ang) * sp,
            vy: Math.sin(ang) * sp,
            life: 40 + Math.random() * 30,
            maxLife: 70,
            color: r.color,
            size: 2 + Math.random() * 2
          })
        }
      }

      const render = () => {
        // 已停止(用户点击关闭): 立即终止, 不再画下一帧
        if (this._fwStopped) return
        // 基于时间增量, 保证不同帧率下速度一致
        const now = Date.now()
        const dt = Math.min(50, now - last) / 16.7
        last = now
        t += dt

        ctx.clearRect(0, 0, W, H)
        ctx.fillStyle = 'rgba(10,10,20,0.3)'
        ctx.fillRect(0, 0, W, H)

        // 每 ~350ms 放一发
        if (t % 21 < 1 && rockets.length < 5) spawnRocket()

        for (let i = rockets.length - 1; i >= 0; i--) {
          const r = rockets[i]
          ctx.beginPath()
          ctx.arc(r.x, r.y, 3, 0, Math.PI * 2)
          ctx.fillStyle = '#FFE9A8'
          ctx.fill()
          r.y += r.vy * dt
          if (r.y <= r.targetY) {
            explode(r)
            rockets.splice(i, 1)
          }
        }

        for (let i = sparks.length - 1; i >= 0; i--) {
          const s = sparks[i]
          s.x += s.vx * dt
          s.y += s.vy * dt
          s.vy += 0.08 * dt   // 重力
          s.vx *= 0.985
          s.vy *= 0.985
          s.life -= dt
          if (s.life <= 0) { sparks.splice(i, 1); continue }
          ctx.globalAlpha = Math.max(0, s.life / s.maxLife)
          ctx.beginPath()
          ctx.arc(s.x, s.y, s.size, 0, Math.PI * 2)
          ctx.fillStyle = s.color
          ctx.fill()
        }
        ctx.globalAlpha = 1

        this._fwRaf = canvas.requestAnimationFrame(render)
      }

      render()

      // 3 秒烟花结束后: 若用户没点击关闭, 弹出"潮鹰NO.1"艺术字
      this._fwTimer = setTimeout(() => {
        this._fwTimer = null
        if (this.data.showFireworks) {
          this.setData({ showFwTitle: true })
        }
      }, 3000)
    })
  }
})
