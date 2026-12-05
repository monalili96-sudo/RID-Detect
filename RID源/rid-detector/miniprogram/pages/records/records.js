// pages/records/records.js - 过往侦测记录: 机型/SN/最大高度/飞手坐标
const proto = require('../../utils/protocol')
const wl = require('../../utils/whitelist')
const app = getApp()

Page({
  data: {
    records: [],
    count: 0,
    todayCount: 0
  },

  onShow() {
    this.load()
    // 实时刷新: 记录落盘后事件通知重载(停留在本页也能看到新记录)
    proto.setRecordListener(() => this.load())
  },

  onHide() {
    proto.setRecordListener(null)
  },

  onUnload() {
    proto.setRecordListener(null)
  },

  load() {
    const records = proto.getRecords()
    // 当天记录总数
    const todayCount = proto.todayCount()
    // 格式化显示
    const list = records.map((r) => {
      const maxAltN = Number(r.maxAlt)
      const opLatN = Number(r.op_lat)
      const opLonN = Number(r.op_lon)
      return {
        key: r.key,
        id: r.id || '-',
        model: r.model || proto.uaTypeName(r.ua_type),
        maxAlt: isFinite(maxAltN) ? maxAltN : 0,
        maxAltStr: (isFinite(maxAltN) && maxAltN > 0) ? Math.round(maxAltN) + 'm' : '--',
        op: (isFinite(opLatN) && isFinite(opLonN)) ? `${opLatN.toFixed(6)}, ${opLonN.toFixed(6)}` : '-',
        time: this.fmtTime(r.firstSeen || r.ts),
        endTime: this.fmtTime(r.lastSeen || r.ts),
        hot: (isFinite(maxAltN) && maxAltN) > 120,
        wl: wl.isWhitelisted(r.id)   // 白名单标记(列表绿字显示; 增删在白名单管理页/记录详情页)
      }
    })
    this.setData({ records: list, count: list.length, todayCount })
  },

  fmtTime(ts) {
    if (!ts) return '-'
    const d = new Date(ts * 1000)
    const p = (n) => (n < 10 ? '0' + n : '' + n)
    return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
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
  },

  // 点击记录卡片 → 详情页
  onTapCard(e) {
    const key = e.currentTarget.dataset.key
    if (!key) return
    wx.navigateTo({ url: '/pages/record-detail/record-detail?key=' + encodeURIComponent(key) })
  },

  onClear() {
    wx.showModal({
      title: '清空记录',
      content: '确定删除所有过往侦测记录吗?\n(同时清除设备端固件里保存的历史, 下次连接不再回传)',
      success: (res) => {
        if (res.confirm) {
          proto.clearRecords()
          // 联动清固件 LittleFS 历史: 发 {"cmd":"histclear"} 给设备
          // (否则下次连接 hist 命令会把固件残留老记录再次合回记录页 —— Mini 3 幽灵记录的根源)
          const ch = app.globalData.bleCh
          if (ch && app.globalData.connected) {
            const ble = require('../../utils/ble')
            ble.send(ch.deviceId, ch.serviceId, ch.rx, '{"cmd":"histclear"}')
              .then(() => console.log('[records] 已请求清空固件历史'))
              .catch((e) => console.error('[records] 清固件历史失败:', e))
          }
          this.load()
        }
      }
    })
  },

  // ---------- 导出记录 (CSV 格式, Excel 可直接打开) ----------
  onExport() {
    const records = proto.getRecords()
    if (!records.length) {
      wx.showToast({ title: '暂无记录可导出', icon: 'none' })
      return
    }
    // \uFEFF BOM 防止 Excel 打开中文乱码; 字段含逗号/引号时包裹
    const esc = (v) => {
      const s = (v === undefined || v === null) ? '' : String(v)
      return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
    }

    // ---------- SpreadsheetML XML (Office 2003 格式, Excel 直接打开等同 xlsx) ----------
    // 选用原因: 零依赖 (无需 npm xlsx + 构建), 一份 XML Excel 全兼容
    // 行级样式: 超高(红色) / 白名单(绿色) / 普通(默认黑)
    const xesc = (v) => {
      const s = (v === undefined || v === null) ? '' : String(v)
      return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    }
    const xcell = (v, type, style) => {
      const t = type ? ` ss:Type="${type}"` : ''
      const s = style ? ` ss:StyleID="${style}"` : ''
      return `<Cell${s}><Data${t}>${xesc(v)}</Data></Cell>`
    }
    let xml = '<?xml version="1.0"?>\n'
    xml += '<?mso-application progid="Excel.Sheet"?>\n'
    xml += '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
    xml += 'xmlns:o="urn:schemas-microsoft-com:office:office" '
    xml += 'xmlns:x="urn:schemas-microsoft-com:office:excel" '
    xml += 'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">\n'
    // 样式: 表头(粗体+浅绿底) / 超高(红) / 白名单(绿) / 普通
    xml += '<Styles>'
    xml += '<Style ss:ID="hdr"><Font ss:Bold="1"/><Interior ss:Color="#E0F0E8" ss:Pattern="Solid"/></Style>'
    xml += '<Style ss:ID="hot"><Font ss:Color="#A32D2D" ss:Bold="1"/></Style>'
    xml += '<Style ss:ID="wl"><Font ss:Color="#0F6E56" ss:Bold="1"/></Style>'
    xml += '</Styles>\n'
    xml += '<Worksheet ss:Name="侦测记录"><Table>\n'
    // 列宽
    ;[110, 180, 100, 100, 100, 110, 110, 160, 160, 90, 90].forEach((w) => {
      xml += `<Column ss:Width="${w}"/>\n`
    })
    // 表头
    const headers = ['机型', '序列号', '最大高度(m)', '飞行距离(m)', '飞行时长',
                     '飞手纬度', '飞手经度', '首次发现', '结束时间', '超高(>120m)', '白名单']
    xml += '<Row ss:StyleID="hdr">'
    headers.forEach((h) => { xml += xcell(h, 'String') })
    xml += '</Row>\n'
    // 数据行
    records.forEach((r) => {
      const maxAlt = Number(r.maxAlt) || 0
      const isWl = wl.isWhitelisted(r.id)
      const isHot = maxAlt > 120
      // 白名单优先 (绿), 超高 (红), 普通 (默认)
      const style = isWl ? 'wl' : (isHot ? 'hot' : '')
      xml += '<Row>'
      xml += xcell(r.model || proto.uaTypeName(r.ua_type), 'String', style)
      xml += xcell(r.id || '', 'String', style)
      xml += xcell(maxAlt, 'Number', style)
      xml += xcell(Math.round(Number(r.dist) || 0), 'Number', style)
      xml += xcell(this.fmtDur(r.lastSeen, r.firstSeen), 'String', style)
      xml += xcell(r.op_lat || '', 'Number', style)
      xml += xcell(r.op_lon || '', 'Number', style)
      xml += xcell(this.fmtTime(r.firstSeen || r.ts), 'String', style)
      xml += xcell(this.fmtTime(r.lastSeen || r.ts), 'String', style)
      xml += xcell(isHot ? '是' : '否', 'String', style)
      xml += xcell(isWl ? '是' : '否', 'String', style)
      xml += '</Row>\n'
    })
    xml += '</Table></Worksheet></Workbook>'

    const fs = wx.getFileSystemManager()
    // 文件后缀用 .xls (Excel 2003 XML 格式), Excel 双击直接打开; 微信分享识别为电子表格
    const filePath = `${wx.env.USER_DATA_PATH}/rid_records_${Date.now()}.xls`
    fs.writeFile({
      filePath: filePath,
      data: xml,
      encoding: 'utf8',
      success: () => {
        wx.shareFileMessage({
          filePath: filePath,
          fileName: 'RID侦测记录.xls',
          success: () => {},
          fail: (err) => {
            console.error('[records] 分享失败:', err)
            wx.showModal({
              title: '导出成功',
              content: '文件已生成, 分享面板未弹出请重试',
              showCancel: false
            })
          }
        })
      },
      fail: (err) => {
        console.error('[records] 写文件失败:', err)
        wx.showToast({ title: '导出失败', icon: 'none' })
      }
    })
  }
})
