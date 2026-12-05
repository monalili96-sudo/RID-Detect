// utils/ble.js
// BLE 连接封装: 搜索 RID-Probe 设备 → 连接 → 订阅 NUS TX 通知 → 按行回调
// 服务:   6E400001-B5A3-F393-E0A9-E50E24DCCA9E
// 读/通知:6E400003-... (TX)   写: 6E400002-... (RX)

const NUS_SERVICE = '6E400001-B5A3-F393-E0A9-E50E24DCCA9E'
const NUS_TX = '6E400003-B5A3-F393-E0A9-E50E24DCCA9E'
const NUS_RX = '6E400002-B5A3-F393-E0A9-E50E24DCCA9E'
const NAME_PREFIX = 'RID' // 设备广播名前缀, 用于过滤

let adapterOpen = false
let buffer = '' // 粘包缓冲
let s_changeHandler = null // 当前活跃接收回调(防止重复连接注册多个回调并发抢 buffer)

function ensureAdapter() {
  return new Promise((resolve, reject) => {
    if (adapterOpen) return resolve()
    wx.openBluetoothAdapter({
      success: () => { adapterOpen = true; resolve() },
      fail: (err) => {
        // 已打开但状态未知时, 兼容处理
        if (err && err.errCode === 10001) { adapterOpen = true; resolve() }
        else reject(err)
      }
    })
  })
}

// 搜索设备, onDevice 每发现一个回调 {deviceId, name, rssi, advertisServiceUUIDs}
function startDiscovery(onDevice) {
  return ensureAdapter().then(() => {
    wx.startBluetoothDevicesDiscovery({
      allowDuplicatesKey: true,
      interval: 0,
      powerLevel: 'high',
      success: () => {
        wx.onBluetoothDeviceFound((res) => {
          ;(res.devices || []).forEach((d) => {
            const name = d.name || d.localName || ''
            if (name.indexOf(NAME_PREFIX) === 0) {
              onDevice({ deviceId: d.deviceId, name: name, rssi: d.RSSI, services: d.advertisServiceUUIDs || [] })
            }
          })
        })
      },
      fail: (err) => { throw err }
    })
  })
}

function stopDiscovery() {
  return new Promise((resolve) => {
    wx.stopBluetoothDevicesDiscovery({ complete: () => resolve() })
  })
}

// 连接并订阅通知; 每次收到数据按 \n 拆行回调 onLine(json字符串)
function connect(deviceId, onLine) {
  buffer = ''
  // 移除旧接收回调: 多次连接会注册多个 wx.onBLECharacteristicValueChange,
  // 多回调并发往共享 buffer 追加会互相抢行, 导致 JSON 被拆乱 parseLine 全失败
  if (s_changeHandler) {
    try { wx.offBLECharacteristicValueChange(s_changeHandler) } catch (e) {}
    s_changeHandler = null
  }
  return new Promise((resolve, reject) => {
    wx.createBLEConnection({
      deviceId: deviceId,
      timeout: 10000,
      success: () => {
        wx.setBLEMTU({ deviceId: deviceId, mtu: 512, success: () => {}, fail: () => {} })
        wx.getBLEDeviceServices({
          deviceId: deviceId,
          success: (res) => {
            const svc = (res.services || []).find((s) => s.uuid.toUpperCase() === NUS_SERVICE)
            if (!svc) return reject(new Error('未找到 NUS 服务'))
            wx.getBLEDeviceCharacteristics({
              deviceId: deviceId,
              serviceId: svc.uuid,
              success: (r) => {
                const tx = (r.characteristics || []).find((c) => c.uuid.toUpperCase() === NUS_TX)
                const rx = (r.characteristics || []).find((c) => c.uuid.toUpperCase() === NUS_RX)
                if (!tx || !rx) return reject(new Error('未找到收发特征'))
                wx.notifyBLECharacteristicValueChange({
                  deviceId: deviceId, serviceId: svc.uuid, characteristicId: tx.uuid, state: true,
                  success: () => {
                    const handler = (evt) => {
                      if (evt.deviceId !== deviceId) return
                      const bytes = new Uint8Array(evt.value)
                      let text = ''
                      for (let i = 0; i < bytes.length; i++) text += String.fromCharCode(bytes[i])
                      buffer += text
                      console.log('[rx]', bytes.length + 'B → buffer=' + buffer.length)   // 诊断: 确认 BLE 收到数据
                      let idx = buffer.indexOf('\n')
                      while (idx >= 0) {
                        const line = buffer.slice(0, idx).trim()
                        if (line) onLine(line)
                        buffer = buffer.slice(idx + 1)
                        idx = buffer.indexOf('\n')
                      }
                    }
                    s_changeHandler = handler
                    wx.onBLECharacteristicValueChange(handler)
                    resolve({ tx, rx, serviceId: svc.uuid })
                  },
                  fail: reject
                })
              },
              fail: reject
            })
          },
          fail: reject
        })
      },
      fail: reject
    })
  })
}

// 发送数据: 手动分包(每片≤20B, 兼容 MTU 协商失败/机型差异), 逐片发送
function send(deviceId, serviceId, rxCharId, str) {
  console.log('[ble] send:', str)   // 调试: 确认 send 被调用
  return new Promise((resolve, reject) => {
    const bytes = []
    for (let i = 0; i < str.length; i++) bytes.push(str.charCodeAt(i) & 0xff)
    const CHUNK = 20
    let idx = 0
    const sendNext = () => {
      if (idx >= bytes.length) return resolve()
      const end = Math.min(idx + CHUNK, bytes.length)
      const piece = bytes.slice(idx, end)
      idx = end
      wx.writeBLECharacteristicValue({
        deviceId: deviceId, serviceId: serviceId, characteristicId: rxCharId,
        value: new Uint8Array(piece).buffer,   // 普通数组无 .buffer, 必须转 Uint8Array 取底层 ArrayBuffer
        success: () => setTimeout(sendNext, 40),
        fail: (err) => {
          console.error('[ble] write fail:', JSON.stringify(err))
          reject(err)
        }
      })
    }
    sendNext()
  })
}

function disconnect(deviceId) {
  adapterOpen = false
  return new Promise((resolve) => {
    wx.closeBLEConnection({ deviceId: deviceId, complete: () => resolve() })
    wx.closeBluetoothAdapter({ complete: () => resolve() })
  })
}

module.exports = { startDiscovery, stopDiscovery, connect, send, disconnect, NUS_SERVICE, NAME_PREFIX }
