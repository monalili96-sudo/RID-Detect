// app.js - RID 侦测手机平台
App({
  globalData: {
    appVersion: '0.6.2(6)', // 小程序版本号 —— 修小BUG加括号序号
                            // 0.6.2(6) (2026-08-23): 记录详情 banner 文字 &gt; 改为 > (wxml 文本节点不解析 HTML 实体)
                            // 0.6.2(5) (2026-08-23): 实时侦测去掉白名单按钮(添加统一在记录/我的页), 白名单无人机仅标注"白名单"小框+绿框(保留 0.6.2(4) 绿框设计)
                            // 0.6.2(4) (2026-08-23): 实时列表白名单按钮移到无人机名字后(不再遮挡高度) + 行加绿色左边框(与记录页一致) + 点击只变按钮颜色(去toast/去标签)
                            // 0.6.2(3) (2026-08-23): 架次时间彻底修复 —— R_/H_ 前缀分离(实时数据+hist互不影响);
                            //   删 mergeTarget 10秒节流 saveRecord(导致 lastSeen 持续被推到当前);
                            //   实时数据只在"新出现/消失"时落盘, hist 下发不与已有合并(每条独立架次);
                            //   disconnect 清空 devices 列表(必须重新搜索才能再连, 避免连接失败假象)
                            // 0.6.2(2) (2026-08-23): 记录页白名单补"白名单"三字标签 + 我的页防区/告警备注文字删除 + 导出 Excel (SpreadsheetML XML, 零依赖 Excel 直接打开)
                            // 0.6.2(1) (2026-08-23): 白名单记录显示与超限一致 — 绿色框 + 型号绿色(SN恢复黑色), 超高时白名单优先不报警
                            // 0.6.2 (2026-08-23): 侦测器位置跟随手机 — 未固定位置时每5秒定位, 设备坐标随人移动(随身场景, 无需重载刷新)
                            // 0.6.1(2) (2026-08-23): 删除白名单界面的解释性注释文字(管理页/我的页 tip)
                            // 0.6.1(1) (2026-08-23): 记录页白名单按钮移到详情页(不再挡导出按钮) + 列表白名单SN绿字 + 导出CSV加白名单列 + 详情页文本可长按复制/SN一键复制
                            // 0.6.1 (2026-08-23): 白名单功能(本地) — 加入后不报警(哪怕超高), 实时列表快捷按钮 + 白名单管理页
                            // 0.5.3(3) (2026-08-23): demo坐标二次转换修复等小修(并入 0.6.1 白名单版)
                            // 0.5.3(2) (2026-08-22): demo模拟数据坐标二次转换修复(点标记错乱/坐标偏移) + 飞手标记callout + 超限→超高
                            // 0.5.3(1) (2026-08-22): 架次时间修复 — mergeHistRecord 无效时间戳不覆盖已有记录时间
                            // 0.5.3 (2026-08-22): 序列号初始显示原始广播名(不被备注名覆盖) — 配套固件V0.9.3
                            // 0.5.2 (2026-08-22): 设备SN真实显示(sn命令) + 记录页清空联动固件histclear
                            // 0.5.1 (2026-08-22): 列表布局合并 + 点击放大跳转 + 时间叠加修复(endTime) + marker锚点居中
                            // 0.5.0 (2026-08-21): V0.9.0 固件配套版本
    connected: false,      // 是否已连接验证机
    deviceId: '',          // 已连接设备 ID
    deviceName: '',
    bleCh: null,           // 当前连接通道 { deviceId, serviceId, rx } (记录页清空联动用)
    targets: {},           // mac -> 目标对象(见 utils/protocol.js)
    history: {},           // key -> 轨迹点数组 [{latitude, longitude, ts}]
    deviceLoc: null,       // 侦测设备位置 {latitude, longitude} (手动设置或手机 GPS)
    demoMode: false,       // 模拟数据模式(无硬件时自测 UI)
    isDev: false,          // 开发/体验版(正式版隐藏模拟开关)
    lastMessage: '',       // 最近一条原始消息
    msgCount: 0
  },
  onLaunch() {
    // 正式版(release)不启用模拟数据开关
    try {
      const info = wx.getAccountInfoSync()
      this.globalData.isDev = (info.miniProgram.envVersion !== 'release')
      console.log('[app] version=' + this.globalData.appVersion + ' env=' + info.miniProgram.envVersion)
    } catch (e) {
      this.globalData.isDev = true
    }
  }
})
