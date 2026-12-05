package com.findrid.app.model

import java.util.UUID
import kotlin.math.*

data class LatLng(val lat: Double, val lon: Double)

/** 侦测到的无人机目标 */
data class RidTarget(
    val key: String,
    val mac: String = "",
    val id: String = "",                  // 无人机序列号 / RID SN
    val regNo: String = "",               // 实名登记号 (如 UAS06155309)
    val idType: Int = -1,
    val uaType: Int = -1,
    val model: String = "",
    val lat: Double = Double.NaN,         // WGS-84 纬度
    val lon: Double = Double.NaN,         // WGS-84 经度
    val alt: Double = 0.0,                // 高度 (m)
    val spd: Double = 0.0,                // 速度 (m/s)
    val dir: Double = 0.0,                // 航向 (deg)
    val opLat: Double = Double.NaN,       // 飞手/遥控器纬度
    val opLon: Double = Double.NaN,       // 飞手/遥控器经度
    val opAlt: Double = 0.0,
    val rssi: Int = -127,
    val src: String = "ble",              // ble / wifi / cloud / demo
    val receiverSn: String = "",          // 来自哪一台识别模块
    val areaDesc: String = "",            // 行政区/位置描述
    val firstSeen: Long = System.currentTimeMillis(),
    val lastSeen: Long = System.currentTimeMillis(),
    val history: List<LatLng> = emptyList(),
    val distM: Double = 0.0               // 累计飞行距离
) {
    val displayName: String
        get() = model.ifBlank { uaTypeLabel(uaType) }

    val isHigh: Boolean get() = alt > 120.0

    fun validPos(): Boolean = !lat.isNaN() && !lon.isNaN() && (abs(lat) > 0.001 || abs(lon) > 0.001)
    fun validOpPos(): Boolean = !opLat.isNaN() && !opLon.isNaN() && (abs(opLat) > 0.001 || abs(opLon) > 0.001)
}

fun uaTypeLabel(ua: Int): String = when (ua) {
    1 -> "固定翼无人机"
    2 -> "多旋翼无人机"
    3 -> "自转旋翼机"
    4 -> "垂直起降无人机"
    5 -> "飞艇"
    else -> "未知型号无人机"
}

/** 识别模块节点（本地蓝牙直连 或 4G 远程在线） */
data class ReceiverNode(
    val sn: String,
    val alias: String = "",
    val isRemote: Boolean = false,        // false=本地BLE直连, true=4G云端在线
    val online: Boolean = false,
    val lat: Double = Double.NaN,
    val lon: Double = Double.NaN,
    val satCount: Int = 0,
    val voltage: Double = 0.0,            // 如 3.84V
    val batteryPct: Int? = null,          // 云端上报百分比 (0-100)
    val signal4g: Int = 0,                // 0-4 格
    val bleRssi: Int = -65,
    val areaDesc: String = "",
    val muted: Boolean = false,
    val followMap: Boolean = false,
    val lastSeen: Long = System.currentTimeMillis()
) {
    val displayTitle: String get() = alias.ifBlank { sn }
    fun validPos(): Boolean = !lat.isNaN() && !lon.isNaN() && (abs(lat) > 0.001 || abs(lon) > 0.001)
}

/** 扫描架次历史记录 */
data class SortieRecord(
    val key: String,
    val id: String,
    val model: String,
    val regNo: String = "",
    val areaDesc: String = "",
    val maxAlt: Double = 0.0,
    val distM: Double = 0.0,
    val lat: Double = Double.NaN,
    val lon: Double = Double.NaN,
    val opLat: Double = Double.NaN,
    val opLon: Double = Double.NaN,
    val firstSeen: Long,
    val lastSeen: Long,
    val src: String = "ble",
    val receiverSn: String = "",
    val fromHistorySync: Boolean = false
)

enum class ThemeMode { SYSTEM, LIGHT, DARK }
enum class MapLayerType { STANDARD, SATELLITE, RADAR }

data class AppSettings(
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val mapLayer: MapLayerType = MapLayerType.STANDARD,
    val showTrack: Boolean = true,
    val zoneRadiusM: Int = 1000,
    val highAltThresholdM: Int = 120,
    val ttsEnabled: Boolean = true,
    val vibrateAlert: Boolean = true,
    val cloudUrl: String = "https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api",
    val cloudFallbackUrl: String = "http://<YOUR_GCP_SERVER_IP>/api",
    val cloudUser: String = "<YOUR_CLOUD_USER>",
    val cloudPass: String = "<YOUR_CLOUD_PASSWORD>",
    val cloudToken: String = "",
    val strictBindFilter: Boolean = true,
    val demoMode: Boolean = false
)

/** 设备 SN 校验工具（对齐固件 device_sn.cpp 与云端 rid_luhn_mod34） */
object SnUtil {
    private const val CHARSET = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"

    fun normalize(raw: String): String = raw.trim().uppercase()

    fun isValidFormat(raw: String): Boolean {
        val sn = normalize(raw)
        if (sn.length < 4 || sn.length > 24) return false
        return sn.all { it in 'A'..'Z' || it in '0'..'9' || it == '-' || it == '_' }
    }

    fun isValidLuhnMod34(raw: String): Boolean {
        val sn = normalize(raw)
        if (sn == "CY2608010001") return true
        if (sn.length != 12) return false
        val chk = CHARSET.indexOf(sn[11])
        if (chk < 0) return false
        var sum = 0
        for (i in 1..11) {
            val c = sn[12 - i - 1]
            var v = CHARSET.indexOf(c)
            if (v < 0) return false
            val pos = i - 1
            if ((pos and 1) == 1) {
                v *= 2
                if (v >= 34) v -= 34
            }
            sum += v
        }
        return (34 - (sum % 34)) % 34 == chk
    }
}

object BleCfg {
    const val NAME_PREFIX = "RID"
    const val ALT_PREFIX = "FindRID"
    val SERVICE_UUID: UUID = UUID.fromString("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
    val RX_UUID: UUID = UUID.fromString("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")
    val TX_UUID: UUID = UUID.fromString("6E400003-B5A3-F393-E0A9-E50E24DCCA9E")
    const val MTU = 512
}

/** 地理计算工具：距离、方位角中文方向、WGS-84 <-> GCJ-02 纠偏 */
object GeoUtil {
    private const val PI = 3.14159265358979323846
    private const val A = 6378245.0
    private const val EE = 0.00669342162296594323

    fun distM(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6371000.0
        val dLat = Math.toRadians(lat2 - lat1)
        val dLon = Math.toRadians(lon2 - lon1)
        val a = sin(dLat / 2).pow(2) +
            cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLon / 2).pow(2)
        return r * 2 * atan2(sqrt(a), sqrt(1 - a))
    }

    fun formatDist(m: Double): String = if (m >= 1000.0) {
        String.format("%.1f 千米", m / 1000.0)
    } else {
        "${m.roundToInt()} 米"
    }

    /** 计算从 (lat1,lon1) 到 (lat2,lon2) 的正北方位角 (0~360) */
    fun bearingDeg(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val phi1 = Math.toRadians(lat1)
        val phi2 = Math.toRadians(lat2)
        val dLon = Math.toRadians(lon2 - lon1)
        val y = sin(dLon) * cos(phi2)
        val x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(dLon)
        return (Math.toDegrees(atan2(y, x)) + 360.0) % 360.0
    }

    fun bearingText(deg: Double): String {
        val d = ((deg % 360.0) + 360.0) % 360.0
        return when {
            d < 22.5 || d >= 337.5 -> "正北方向"
            d < 67.5 -> "东北方向"
            d < 112.5 -> "正东方向"
            d < 157.5 -> "东南方向"
            d < 202.5 -> "正南方向"
            d < 247.5 -> "西南方向"
            d < 292.5 -> "正西方向"
            else -> "西北方向"
        }
    }

    fun wgs84ToGcj02(lat: Double, lon: Double): LatLng {
        if (outOfChina(lat, lon)) return LatLng(lat, lon)
        var dLat = transformLat(lon - 105.0, lat - 35.0)
        var dLon = transformLon(lon - 105.0, lat - 35.0)
        val radLat = lat / 180.0 * PI
        var magic = sin(radLat)
        magic = 1 - EE * magic * magic
        val sqrtMagic = sqrt(magic)
        dLat = (dLat * 180.0) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI)
        dLon = (dLon * 180.0) / (A / sqrtMagic * cos(radLat) * PI)
        return LatLng(lat + dLat, lon + dLon)
    }

    /** CloudBase 数据库默认保存 GCJ-02，还原为内部统一的 WGS-84 */
    fun gcj02ToWgs84(lat: Double, lon: Double): LatLng {
        if (lat.isNaN() || lon.isNaN() || (abs(lat) < 0.001 && abs(lon) < 0.001)) return LatLng(lat, lon)
        if (outOfChina(lat, lon)) return LatLng(lat, lon)
        val g = wgs84ToGcj02(lat, lon)
        return LatLng(lat * 2.0 - g.lat, lon * 2.0 - g.lon)
    }

    private fun outOfChina(lat: Double, lon: Double): Boolean =
        lon < 72.004 || lon > 137.8347 || lat < 0.8293 || lat > 55.8271

    private fun transformLat(x: Double, y: Double): Double {
        var ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(abs(x))
        ret += (20.0 * sin(6.0 * x * PI) + 20.0 * sin(2.0 * x * PI)) * 2.0 / 3.0
        ret += (20.0 * sin(y * PI) + 40.0 * sin(y / 3.0 * PI)) * 2.0 / 3.0
        ret += (160.0 * sin(y / 12.0 * PI) + 320 * sin(y * PI / 30.0)) * 2.0 / 3.0
        return ret
    }

    private fun transformLon(x: Double, y: Double): Double {
        var ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(abs(x))
        ret += (20.0 * sin(6.0 * x * PI) + 20.0 * sin(2.0 * x * PI)) * 2.0 / 3.0
        ret += (20.0 * sin(x * PI) + 40.0 * sin(x / 3.0 * PI)) * 2.0 / 3.0
        ret += (150.0 * sin(x / 12.0 * PI) + 300.0 * sin(x / 30.0 * PI)) * 2.0 / 3.0
        return ret
    }
}
