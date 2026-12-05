// pages/map/map.js - 地图页(默认首页): 上 2/3 地图(侦测圈/无人机/轨迹) + 下 1/3 实时数据
const ble = require('../../utils/ble')
const proto = require('../../utils/protocol')
const marker = require('../../utils/marker')
const pmc = require('../../utils/pmc_db')   // PMC 机型识别表(SN 第 5-8 位 → 大疆型号)
const coord = require('../../utils/coord')   // WGS84 → GCJ-02 转换(腾讯地图坐标系)
const wl = require('../../utils/whitelist')  // 白名单(不报警)
const app = getApp()

Page({
  data: {
    latitude: 31.2304,
    longitude: 121.4737,
    scale: 15,
    circles: [],
    markers: [],
    list: [],          // 实时侦测列表
    droneCount: 0,     // 在线无人机数量(左下角统计)
    connected: false,
    deviceName: '',
    demoMode: false,
    isDev: false,
    trailOn: false,      // 查看轨迹开关(点开选中目标, 再点取消)
    zoneRadius: 0,     // 防区半径(0=关闭), 300-1000m
    action: { show: false, name: '', kind: '', coord: '', lat: 0, lon: 0 },  // 点击图标弹出的操作面板
  },

  // 监听 map 视野变化(缩放/平移)
  onRegionChange() {},

  onShow() {
    // 地图页常驻: 连接状态下无需额外操作; 显示连接状态
    this.setData({ connected: app.globalData.connected, deviceName: app.globalData.deviceName })
    // 同步防区设置(我的页可能改过): 半径或侦测器位置变化都重画圈
    const zoneRadius = Number(wx.getStorageSync('zoneRadius') || 0)
    const savedLoc = wx.getStorageSync('deviceLoc')
    if (savedLoc) app.globalData.deviceLoc = savedLoc   // 侦测器位置以存储为准
    if (zoneRadius !== this.data.zoneRadius) {
      this.setData({ zoneRadius })
    }
    // 每次回到页面都按最新中心重画圈(侦测器位置可能已变)
    const loc = this.getZoneCenter()
    if (loc) this.updateCircle(loc, this.data.zoneRadius)
  },

  onLoad(options) {
    const saved = wx.getStorageSync('deviceLoc')
    if (saved) app.globalData.deviceLoc = saved

    this.setData({
      isDev: app.globalData.isDev,
      demoMode: app.globalData.demoMode,
      zoneRadius: Number(wx.getStorageSync('zoneRadius') || 0)
    })

    // 从分享卡片进入: 定位到分享的无人机位置
    if (options && options.lat && options.lon) {
      this.setData({
        latitude: Number(options.lat),
        longitude: Number(options.lon),
        scale: 17
      })
    }

    this.refreshTimer = setInterval(() => this.refresh(), 1500)
    this.getMyLocation()
    // 随身侦测器位置跟随: 未在"我的"页固定设备位置时, 侦测器=随身携带,
    // 位置始终跟手机走(人坐车出发, 设备坐标跟着动), 不再需要重新载入小程序刷新
    this.locTimer = setInterval(() => this.followDeviceLoc(), 5000)
  },

  // 侦测器位置跟随手机: 只有用户在"我的"里手动设置过设备位置(固定)才不跟随
  followDeviceLoc() {
    if (wx.getStorageSync('deviceLoc')) return   // 已固定位置 → 不跟随
    wx.getLocation({
      type: 'gcj02',
      success: (loc) => {
        const my = { latitude: loc.latitude, longitude: loc.longitude }
        app.globalData.myLoc = my
        app.globalData.deviceLoc = my   // 侦测器位置 = 手机位置(随人移动)
        // 防区开着 → 圈跟着走
        if (this.data.zoneRadius > 0) this.updateCircle(my, this.data.zoneRadius)
      },
      fail: () => {}   // 定位失败静默, 下一轮再试
    })
  },

  // 模拟数据开关(仅开发/体验版显示, 正式版隐藏)
  toggleDemo() {
    this.stopZoneAlert()
    const demoMode = !this.data.demoMode
    this.setData({ demoMode })
    app.globalData.demoMode = demoMode
    if (demoMode) {
      wx.showToast({ title: '已开启模拟数据', icon: 'none' })
      // demo 基准: 优先手机定位, 否则用当前地图中心(保证模拟机一定在视野内)
      const hasLoc = app.globalData.myLoc && app.globalData.myLoc.latitude
      const base = hasLoc ? app.globalData.myLoc
                          : { latitude: this.data.latitude, longitude: this.data.longitude }
      app.globalData.targets = proto.generateDemoTargets(base)
      // 无定位时把地图中心移到 demo 区域(有定位则模拟机就在身边, 视野不动)
      if (!hasLoc) {
        this.setData({ latitude: base.latitude, longitude: base.longitude })
      }
      app.globalData.history = {}
      this.setData({ selKey: '', selName: '' })
    } else {
      app.globalData.targets = {}
      app.globalData.history = {}
      this.setData({ selKey: '', selName: '', list: [] })
    }
    this.refresh()
  },

  onUnload() {
    if (this.refreshTimer) clearInterval(this.refreshTimer)
    if (this.locTimer) clearInterval(this.locTimer)
    this.stopZoneAlert()
  },

  // 切到其他 tab 时停止报警(报警只在防区侦测场景响)
  onHide() {
    this._zoneAlerting = false
    this.stopZoneAlert()
  },

  getMyLocation() {
    wx.getLocation({
      type: 'gcj02',
      success: (loc) => {
        app.globalData.myLoc = { latitude: loc.latitude, longitude: loc.longitude }
        this.setData({
          latitude: loc.latitude,
          longitude: loc.longitude
        })
        // 圈中心优先侦测器位置; 只有侦测器未设置时才跟随手机定位
        const center = this.getZoneCenter()
        this.updateCircle(center || loc, this.data.zoneRadius)
      },
      fail: () => { app.globalData.myLoc = null }
    })
  },

  // 防区圈中心: 优先侦测器位置, 未设置则用我的位置
  getZoneCenter() {
    return app.globalData.deviceLoc || app.globalData.myLoc
  },

  // 更新防区圈(radius 0 = 关闭防区, 不显示圈)
  updateCircle(loc, radius) {
    const r = Number(radius) || 0
    // 注意: circles 置空必须用 null(空数组 [] 微信 map 组件不生效, 圈不会消失)
    // fillColor 用 8 位 hex 半透明(rgba() 在部分真机不渲染); AA=40 ≈ 25% 透明度
    const circles = r > 0 ? [{
      latitude: loc.latitude,
      longitude: loc.longitude,
      color: '#5BA8F5',                    // 圆圈描边
      fillColor: '#5BA8F540',              // 淡蓝半透明填充(不遮挡地图)
      radius: r,                           // 半径 300-1000m
      strokeWidth: 1
    }] : null
    this.setData({ circles })
  },

  // 供"我的"页调用: 防区半径/开关实时变化时, 立即更新地图圈
  onZoneChanged(radius) {
    const r = Number(radius) || 0
    this.setData({ zoneRadius: r })
    const loc = this.getZoneCenter()
    if (loc) {
      this.updateCircle(loc, r)
    } else {
      // 还没定位成功: 先清掉圈, 等定位成功后再按最新半径画
      this.setData({ circles: null })
    }
  },

  // 供"我的"页调用: 侦测器位置变化时, 圈跟着侦测器走
  onDeviceLocChanged() {
    const loc = this.getZoneCenter()
    if (loc) this.updateCircle(loc, this.data.zoneRadius)
  },

  // "我的位置"按钮: 地图回到我的位置, 放在正中间
  onLocateMe() {
    const loc = app.globalData.myLoc
    if (!loc) {
      wx.showToast({ title: '无法获取位置, 请检查定位权限', icon: 'none' })
      return
    }
    this.setData({ latitude: loc.latitude, longitude: loc.longitude, scale: 16 })
  },

  // 点击无人机/飞手标记 → 选中 + 弹出导航/分享操作面板
  onMarkerTap(e) {
    const id = e.detail.markerId
    const key = (this.idKeyMap || {})[id]
    if (!key) return
    const t = app.globalData.targets[key]
    if (!t) return
    const name = (t.id || t.key) || key

    // 判断是无人机(id 2+)还是飞手(id = 无人机id+100)
    const isPilot = id >= 100
    const rawLat = isPilot ? t.op_lat : t.lat
    const rawLon = isPilot ? t.op_lon : t.lon
    if (rawLat === undefined || rawLon === undefined) return

    // 面板坐标显示地图坐标系(GCJ-02), 与 marker 渲染位置一致; demo 不二次转换
    const [lonG, latG] = this.toMap(rawLon, rawLat, t.src)

    this.setData({ selKey: key, selName: name })
    this.refresh()

    // 弹出操作面板
    const kind = isPilot ? '飞手位置' : '无人机位置'
    const coord = latG.toFixed(6) + ', ' + lonG.toFixed(6)
    this.setData({
      action: {
        show: true,
        name: name,
        kind: kind,
        coord: coord,
        lat: latG,
        lon: lonG
      }
    })
  },

  // 关闭操作面板
  closeAction() {
    this.setData({ 'action.show': false })
  },

  // (白名单添加已统一在记录详情页/我的页操作; 实时列表仅标注, 不提供按钮)

  // 导航至此处: 调起微信内置地图导航
  onNavTo() {
    const a = this.data.action
    if (!a || !a.lat) return
    wx.openLocation({
      latitude: a.lat,
      longitude: a.lon,
      name: a.name,
      address: a.kind,
      scale: 18
    })
  },

  // 分享位置: 转发当前目标位置给好友/群
  onShareAppMessage() {
    const a = this.data.action
    let path = '/pages/map/map'
    let title = 'RID 侦测 - 无人机位置'
    if (a && a.lat && a.lon) {
      path = `/pages/map/map?lat=${a.lat}&lon=${a.lon}&name=${encodeURIComponent(a.name || '')}`
      title = `RID 无人机位置: ${a.name}`
    }
    return {
      title: title,
      path: path,
      imageUrl: '/images/drone.png'
    }
  },

  clearSelect() {
    this.setData({ selKey: '', selName: '' })
    this.refresh()
  },

  // 点击实时列表项 → 选中该无人机 + 地图放大跳转到飞手位置
  onTapItem(e) {
    const key = e.currentTarget.dataset.key
    const t = app.globalData.targets[key]
    if (!t) return
    this.setData({ selKey: key, selName: (t.id || key) })
    // 地图中心移到飞手位置并放大(无飞手坐标则定位到无人机)
    // 注意: RID 数据是 WGS84, 地图是 GCJ-02, 必须先转换否则跳转会偏 500m 左右(demo 已是 GCJ-02 不转)
    const lat = t.op_lat || t.lat
    const lon = t.op_lon || t.lon
    if (lat && lon) {
      const [lonG, latG] = this.toMap(lon, lat, t.src)
      this.setData({ latitude: latG, longitude: lonG, scale: 17 })
    }
    this.refresh()
  },

  // 实时轨迹开关: 开 → 显示轨迹线(选中目标) + 按钮绿色; 关 → 隐藏轨迹线
  onViewTrail() {
    if (this.data.trailOn) {
      this.setData({ trailOn: false })          // 关闭: 隐藏轨迹线
      return
    }
    const targets = app.globalData.targets || {}
    const keys = Object.keys(targets)
    if (!keys.length) {
      wx.showToast({ title: '暂无目标', icon: 'none' })
      return
    }
    const k = (this.data.selKey && targets[this.data.selKey]) ? this.data.selKey : keys[0]
    this.setData({ trailOn: true, selKey: k })  // 开启: 显示轨迹线
  },

  // 防区超高告警: 飞手(遥控器)在防区内 且 无人机超高(>120m) → 持续震动 + 报警声
  // 只要飞手还在防区内就反复报警(无人机飞出防区圈也继续报), 条件消失才停
  checkZoneAlert(targets) {
    const zoneRadius = Number(wx.getStorageSync('zoneRadius') || 0)
    const alertSound = wx.getStorageSync('alertSound') !== false  // 默认开
    // 防区未开启 或 提示音关闭 → 立即停掉正在响的报警
    if (zoneRadius <= 0 || !alertSound) {
      this._zoneAlerting = false
      this.stopZoneAlert()
      return
    }
    const center = this.getZoneCenter()
    if (!center) return

    // 条件: 飞手位置在防区内(优先 op_lat/op_lon, 无则用无人机位置) 且 无人机高度 >120m
    // 白名单内的无人机不参与报警(哪怕超高)
    let alerting = false
    Object.keys(targets).forEach((k) => {
      const t = targets[k]
      if (Number(t.alt) <= 120) return            // 只对超高无人机
      if (wl.isWhitelisted(t.id)) return          // 白名单: 不报警
      const fLat = t.op_lat || t.lat              // 遥控器(飞手)位置
      const fLon = t.op_lon || t.lon
      if (!fLat || !fLon) return
      const d = this.distance(center.latitude, center.longitude, fLat, fLon)
      if (d <= zoneRadius) alerting = true
    })

    // 状态机: 满足条件且未在报警 → 启动持续报警; 条件消失且正在报警 → 停止
    if (alerting && !this._zoneAlerting) {
      this._zoneAlerting = true
      this.startZoneAlert()
      wx.showToast({ title: '⚠ 防区内发现超高无人机', icon: 'none' })
    } else if (!alerting && this._zoneAlerting) {
      this._zoneAlerting = false
      this.stopZoneAlert()
    }
  },

  // 持续报警: 每 600ms 长振动一次 + 循环播放报警音(直到 stopZoneAlert)
  startZoneAlert() {
    this.stopZoneAlert()   // 防止重复启动
    // 每次全新创建音频实例(旧实例 stop 后无法可靠再次 play)
    this._alertAudio = wx.createInnerAudioContext()
    this._alertAudio.src = '/audio/alert.wav'
    this._alertAudio.loop = true
    this._alertAudio.volume = 1
    this._alertAudio.play()

    // 持续震动: 每 600ms 一次, 直到停止
    this._alertVibCount = 0
    this._alertVibTimer = setInterval(() => {
      wx.vibrateLong({})
      this._alertVibCount++
    }, 600)
  },

  stopZoneAlert() {
    if (this._alertVibTimer) { clearInterval(this._alertVibTimer); this._alertVibTimer = null }
    if (this._alertStopTimer) { clearTimeout(this._alertStopTimer); this._alertStopTimer = null }
    if (this._alertAudio) {
      this._alertAudio.stop()
      this._alertAudio.destroy()   // 彻底销毁, 下次全新创建
      this._alertAudio = null
    }
  },

  // 两点距离(m) - 简化的球面距离
  distance(lat1, lon1, lat2, lon2) {
    const R = 6371000
    const rad = (d) => (d * Math.PI) / 180
    const dLat = rad(lat2 - lat1)
    const dLon = rad(lon2 - lon1)
    const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(rad(lat1)) * Math.cos(rad(lat2)) *
      Math.sin(dLon / 2) * Math.sin(dLon / 2)
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  },

  // 坐标转换统一入口: RID 数据是 WGS84, 腾讯地图是 GCJ-02, 显示/跳转前必须转换
  // 但 demo 模拟数据基于手机 GCJ-02 位置生成, 本身就是 GCJ-02 —— 再转一次会偏 500m,
  // 导致图标渲染错位、点击命中混乱("点1号显示4号"的根因)
  toMap(lon, lat, src) {
    return (src === 'demo') ? [lon, lat] : coord.wgs84ToGcj02(lon, lat)
  },

  async refresh() {
    const targets = app.globalData.targets || {}

    // 模拟数据移动(仅演示用): 模拟目标(src==='demo')始终移动, 与是否连接真实设备无关
    if (app.globalData.demoMode) {
      const now = Date.now()
      Object.keys(targets).forEach((k) => {
        const t = targets[k]
        if (t.src === 'demo') {
          const dt = 0.00015
          t.lat += Math.cos((t.dir * Math.PI) / 180) * dt
          t.lon += Math.sin((t.dir * Math.PI) / 180) * dt
          t.lastUpdate = now
        }
      })
    }

    proto.pruneTargets(targets)

    // 记录消失的目标(离线)到过往记录
    // 关键: 传 endTime=lastUpdate, 让 lastSeen 用"目标最后一次更新的时间"——
    // 之前用默认 nowSec, 导致每帧 refresh 都把 lastSeen 推到当前时间, 出现 "16:18→23:41" 的 7h+ 时间叠加
    if (this.lastKeys) {
      Object.keys(this.lastKeys).forEach((k) => {
        if (!targets[k]) {
          proto.saveRecord(this.lastKeys[k], { endTime: this.lastKeys[k].lastUpdate || Date.now() })
        }
      })
    }
    // 新出现的目标立即进记录(否则无人机一直在线时记录页永远是空的)
    if (this.lastKeys) {
      Object.keys(targets).forEach((k) => {
        if (!this.lastKeys[k]) proto.saveRecord(targets[k], { endTime: targets[k].lastUpdate || Date.now() })
      })
    }
    // 累计最大高度
    Object.keys(targets).forEach((k) => {
      const t = targets[k]
      if (t.alt > (t.maxAlt || 0)) t.maxAlt = t.alt
    })
    this.lastKeys = Object.assign({}, targets)

    // 轨迹点收集
    app.globalData.history = proto.trackHistory(app.globalData.history, targets)

    // 按信号排序, 分配序列号(列表与地图图标共用)
    // 超高(>120m)无人机置顶显示, 其余按信号排序
    const sortedKeys = Object.keys(targets).sort((a, b) => {
      const hotA = targets[a].alt > 120
      const hotB = targets[b].alt > 120
      if (hotA !== hotB) return hotA ? -1 : 1      // 超高优先
      return (targets[a].rssi || 0) - (targets[b].rssi || 0)
    })
    sortedKeys.forEach((k, i) => { targets[k].seq = i + 1 })

    // 侦测器位置(GCJ-02): 用户设置的设备位置, 或手机定位
    // (声明一次, list 距离计算与 markers 侦测设备标记共用)
    const devLoc = app.globalData.deviceLoc || app.globalData.myLoc

    // 实时列表(带序列号, 显示飞手坐标/高度/速度, 不再显示 RSSI 和来源)
    const list = sortedKeys.map((k) => {
      const t = targets[k]
      const altN = Number(t.alt)
      const opLatN = Number(t.op_lat)
      const opLonN = Number(t.op_lon)
      const spdN = Number(t.spd)
      const altStr = (isFinite(altN) && altN > 0) ? altN.toFixed(1) + 'm' : (isFinite(altN) && altN < 0 ? '无效' : '--')
      // 飞手坐标: 任一为 0/无效时显示 "--"; 与详情页一致 6 位小数
      const opStr = (isFinite(opLatN) && isFinite(opLonN) && (opLatN !== 0 || opLonN !== 0))
        ? `${opLatN.toFixed(6)}, ${opLonN.toFixed(6)}` : '--'
      const spdStr = (isFinite(spdN) && spdN > 0) ? Math.round(spdN) + 'm/s' : '--'
      // 距离 = 侦测器位置 → 无人机 (统一 GCJ-02 坐标系; 无侦测器位置/无目标坐标则 --)
      let distStr = '--'
      if (devLoc && t.lat && t.lon) {
        const [tgLng, tgLat] = this.toMap(t.lon, t.lat, t.src)   // demo 已是 GCJ-02 不二次转换
        const d = this.distance(devLoc.latitude, devLoc.longitude, tgLat, tgLng)
        distStr = d >= 1000 ? (d / 1000).toFixed(2) + 'km' : Math.round(d) + 'm'
      }
      return {
        key: k,
        seq: t.seq,
        id: t.id || '',
        model: t.ua || pmc.pmcModel(t.id) || proto.uaTypeName(t.ua_type),   // 机型: 模拟名/PMC型号/形态兜底
        altStr: altStr,
        spdStr: spdStr,
        opStr: opStr,
        distStr: distStr,
        hot: (isFinite(altN) && altN) > 120,
        wl: wl.isWhitelisted(t.id)   // 白名单标记(不报警 + 显示"白名单"标签)
      }
    })
    // 在线无人机数量(左下角统计)
    const droneCount = list.filter((x) => x.src !== 'demo' || app.globalData.demoMode).length
    this.setData({ list, droneCount })

    // 超高告警: 防区内有超高(>120m)无人机 → 提示音 + 振动
    this.checkZoneAlert(targets)

    // 生成带序列号的图标(无人机小飞机/飞手小遥控器, 蓝色主题)
    const seqs = sortedKeys.map((_, i) => i + 1)
    let icons = { drone: {}, pilot: {} }
    try {
      icons = await marker.ensureIcons(seqs)
    } catch (e) {
      console.error('[map] 图标生成失败:', e)   // 不阻塞地图/轨迹渲染
    }
    // 轨迹点小圆点图标(10 色, 缓存): 实时轨迹开启时用 markers 点串渲染
    let dotIcons = {}
    if (this.data.trailOn) {
      for (const c of marker.COLORS) {
        if (!dotIcons[c]) dotIcons[c] = await marker.makeDot(c)
      }
    }

    // ---- 地图标记 ----
    const markers = []
    this.idKeyMap = {}

    // 自己
    if (app.globalData.myLoc) {
      markers.push({
        id: 0,
        latitude: app.globalData.myLoc.latitude,
        longitude: app.globalData.myLoc.longitude,
        iconPath: '/images/self.png',
        width: 24, height: 24,
        anchor: { x: 0.5, y: 0.5 },   // 图标中心 = 实际位置(轨迹/对齐统一从中心点走)
        callout: { content: '我', display: 'ALWAYS', fontSize: 11, color: '#2C2C2A', bgColor: '#FFFFFF', padding: 4, borderRadius: 4 }
      })
    }

    // 侦测设备(devLoc 已在 list 构建处声明, 复用)
    if (devLoc) {
      markers.push({
        id: 1,
        latitude: devLoc.latitude,
        longitude: devLoc.longitude,
        iconPath: '/images/pilot.png',
        width: 28, height: 28,
        anchor: { x: 0.5, y: 0.5 },   // 图标中心 = 实际位置
        callout: { content: '侦测器', display: 'ALWAYS', fontSize: 11, color: '#FFFFFF', bgColor: '#0F6E56', padding: 4, borderRadius: 4 }
      })
    }

    // 无人机 + 飞手(同序列号, 蓝色主题图标)
    let id = 2
    sortedKeys.forEach((k) => {
      const t = targets[k]
      if (!t.lat && !t.lon) return
      this.idKeyMap[id] = k
      const isSel = k === this.data.selKey
      // 坐标转换统一走 toMap (demo 不二次转换)
      const [lonG, latG] = this.toMap(t.lon, t.lat, t.src)
      markers.push({
        id: id,
        latitude: latG,
        longitude: lonG,
        iconPath: icons.drone[t.seq] || '/images/drone.png',   // 兜底: 图标生成失败不拖垮地图
        width: isSel ? 46 : 40,
        height: isSel ? 46 : 40,
        anchor: { x: 0.5, y: 0.5 },   // 图标中心 = 无人机实际位置(轨迹从中心点连出, 不再从图标底部)
        callout: {
          content: `#${t.seq} ${t.id || t.key}\nRSSI ${t.rssi}${t.alt ? ' · ' + Number(t.alt).toFixed(1) + 'm' : ''}`,
          display: 'ALWAYS', fontSize: 11, color: '#2C2C2A', bgColor: '#FFFFFF', padding: 4, borderRadius: 4
        }
      })
      if (t.op_lat) {
        this.idKeyMap[id + 100] = k   // 飞手标记同样登记, 点击可导航/分享
        const [opLonG, opLatG] = this.toMap(t.op_lon, t.op_lat, t.src)
        markers.push({
          id: id + 100,
          latitude: opLatG,
          longitude: opLonG,
          iconPath: icons.pilot[t.seq] || '/images/pilot.png',   // 兜底
          width: isSel ? 46 : 40,
          height: isSel ? 46 : 40,
          anchor: { x: 0.5, y: 0.5 },   // 图标中心 = 飞手实际位置
          callout: { content: `#${t.seq} 飞手`, display: 'ALWAYS', fontSize: 11, color: '#FFFFFF', bgColor: '#0F6E56', padding: 4, borderRadius: 4 }
        })
      }
      id++
    })

    // 实时轨迹点串: 用 markers 小圆点渲染(绕开 map polyline 渲染 bug, markers 渲染正常)
    // dotIcons 在 ensureIcons 之后已生成(10 色缓存)
    if (this.data.trailOn) {
      const history = app.globalData.history || {}
      let dotId = 2000   // 轨迹点 marker id 偏移(避开 0/1/2..N/+100 标记 id)
      Object.keys(history).forEach((k) => {
        const pts = history[k]
        if (!pts || pts.length < 2) return
        if (!targets[k]) return
        const t = targets[k]
        const color = marker.COLORS[((t.seq || 1) - 1) % marker.COLORS.length]
        const icon = dotIcons[color]
        if (!icon) return
        // 间隔采样最多 40 点/目标, 控制 markers 总量
        const step = Math.max(1, Math.ceil(pts.length / 40))
        for (let i = 0; i < pts.length; i += step) {
          // 坐标转换统一走 toMap(demo 轨迹不二次转换)
          const [ptLonG, ptLatG] = this.toMap(pts[i].longitude, pts[i].latitude, t.src)
          markers.push({
            id: dotId++,
            latitude: ptLatG,
            longitude: ptLonG,
            iconPath: icon,
            width: 10, height: 10,
            anchor: { x: 0.5, y: 0.5 }   // 圆点中心=经纬度(从图标正中间发出, 不占序号格)
          })
        }
      })
    }

    // 注意: 周期性刷新不再 set latitude/longitude,
    // 否则每次刷新都会重置用户手动缩放/平移的视野
    this.setData({ markers: markers })
    this.setData({ list, droneCount })
  }
})
