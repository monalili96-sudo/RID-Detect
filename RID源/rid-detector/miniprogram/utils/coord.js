// utils/coord.js - WGS84 ↔ GCJ-02 坐标转换
// RID 协议使用 WGS84(GPS) 坐标系, 微信小程序腾讯地图使用 GCJ-02(火星坐标) 坐标系
// 中国大陆约 50-500m 偏移, 不转换会全部偏
// 境外坐标(outOfChina) 不转换, 直接返回

const PI = Math.PI
const A = 6378245.0  // 长半轴
const EE = 0.00669342162296594323  // 偏心率平方

function outOfChina(lng, lat) {
  return !(lng > 73.66 && lng < 135.05 && lat > 3.86 && lat < 53.55)
}

function _transformLat(x, y) {
  let ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x))
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0
  ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0
  ret += (160.0 * Math.sin(y / 12.0 * PI) + 320.0 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0
  return ret
}

function _transformLng(x, y) {
  let ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x))
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0
  ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0
  ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0
  return ret
}

// WGS84 → GCJ-02
// 输入: [lng, lat], 输出: [lng, lat] (GCJ-02)
// 境外坐标原样返回
function wgs84ToGcj02(lng, lat) {
  if (lng == null || lat == null) return [lng, lat]
  if (outOfChina(lng, lat)) return [lng, lat]
  let dLat = _transformLat(lng - 105.0, lat - 35.0)
  let dLng = _transformLng(lng - 105.0, lat - 35.0)
  const radLat = lat / 180.0 * PI
  let magic = Math.sin(radLat)
  magic = 1 - EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180.0) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI)
  dLng = (dLng * 180.0) / (A / sqrtMagic * Math.cos(radLat) * PI)
  return [lng + dLng, lat + dLat]
}

// 批量转换: { lat, lon, op_lat, op_lon } → WGS84 转 GCJ-02
// 原地修改对象, 返回同一对象
function convForMap(obj) {
  if (!obj) return obj
  if (obj.lat != null && obj.lon != null) {
    const [lng, lat] = wgs84ToGcj02(obj.lon, obj.lat)
    obj.lat = lat
    obj.lon = lng
  }
  if (obj.op_lat != null && obj.op_lon != null) {
    const [lng, lat] = wgs84ToGcj02(obj.op_lon, obj.op_lat)
    obj.op_lat = lat
    obj.op_lon = lng
  }
  return obj
}

module.exports = { wgs84ToGcj02, convForMap, outOfChina }
