package com.findrid.app.data

import com.findrid.app.model.*
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object Protocol {
    const val STALE_MS = 60_000L
    const val HISTORY_MAX = 100
    const val FLIGHT_GAP_MS = 10 * 60_000L

    fun parseLine(line: String): JSONObject? {
        val s = line.trim()
        if (s.length < 8 || !s.startsWith("{")) return null
        return try {
            val o = JSONObject(s)
            when (o.optString("t")) {
                "d", "r", "s", "sn", "node", "clock", "histclear", "cloudcfg" -> o
                else -> null
            }
        } catch (_: Exception) {
            null
        }
    }

    fun toTarget(
        o: JSONObject,
        oldHistory: List<LatLng> = emptyList(),
        receiverSn: String = ""
    ): RidTarget {
        val mac = o.optString("mac", "")
        val id = o.optString("id", "")
        val key = if (mac.isNotEmpty() && mac != "00:00:00:00:00:00") mac else id.ifEmpty { "unknown" }
        val explicitModel = o.optString("ua", "").ifBlank { PmcDb.model(id) }
        return RidTarget(
            key = key,
            mac = mac,
            id = id,
            regNo = o.optString("reg", o.optString("uas", "")),
            idType = o.optInt("id_type", -1),
            uaType = o.optInt("ua_type", -1),
            model = explicitModel,
            lat = o.optDouble("lat", Double.NaN),
            lon = o.optDouble("lon", Double.NaN),
            alt = o.optDouble("alt", 0.0),
            spd = o.optDouble("spd", 0.0),
            dir = o.optDouble("dir", 0.0),
            opLat = o.optDouble("op_lat", Double.NaN),
            opLon = o.optDouble("op_lon", Double.NaN),
            opAlt = o.optDouble("op_alt", 0.0),
            rssi = o.optInt("rssi", -127),
            src = o.optString("src", "ble"),
            receiverSn = o.optString("rx_sn", receiverSn),
            areaDesc = o.optString("area", ""),
            firstSeen = System.currentTimeMillis(),
            lastSeen = System.currentTimeMillis(),
            history = oldHistory
        )
    }

    fun trackHistory(
        old: List<LatLng>,
        oldTs: Long,
        lat: Double,
        lon: Double,
        now: Long
    ): List<LatLng> {
        if (lat.isNaN() || lon.isNaN() || (lat == 0.0 && lon == 0.0)) return old
        val pt = LatLng(lat, lon)
        val last = old.lastOrNull()
        val moved = last == null || GeoUtil.distM(last.lat, last.lon, lat, lon) >= 2.0
        val aged = now - oldTs >= 2000L
        if (!moved && !aged) return old
        val out = old.toMutableList()
        out.add(pt)
        return if (out.size > HISTORY_MAX) out.subList(out.size - HISTORY_MAX, out.size).toList() else out
    }

    fun formatDateTime(ms: Long): String =
        SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CHINA).format(Date(ms))

    fun formatDateGroup(ms: Long): String =
        SimpleDateFormat("yyyy年M月d日 EEEE", Locale.CHINA).format(Date(ms))

    fun formatTime(ms: Long): String =
        SimpleDateFormat("HH:mm:ss", Locale.CHINA).format(Date(ms))
}

/** 同步老版 pmc_db.js 完整 60 条大疆机型代码表 */
object PmcDb {
    private val PMC_TABLE: Map<String, String> = mapOf(
        "F45T" to "大疆 Mavic 3",
        "F4XF" to "大疆 Mini 3 Pro",
        "F5BM" to "大疆 Matrice 30T",
        "F5FH" to "大疆 Mavic 3E",
        "F5FJ" to "大疆 Matrice 3T",
        "F5YH" to "大疆 Mini 3",
        "F67P" to "大疆 Mavic 3 Classic",
        "F67Q" to "大疆 Mavic 3 Pro",
        "F6N8" to "大疆 Air 3",
        "F6Q8" to "大疆 Mavic 3 Pro",
        "F6W8" to "大疆 Avata 2",
        "F6Z9" to "大疆 Mini 4 Pro",
        "F7C6" to "大疆 Agras T30",
        "F7EZ" to "大疆 Agras T60",
        "F7FV" to "大疆 Matrice 4E",
        "F7K3" to "大疆 Matrice 4T",
        "F87L" to "大疆 Neo",
        "F895" to "大疆 Air 3S",
        "F8DB" to "大疆 M400",
        "F8HG" to "大疆 Matrice 4TD",
        "F8LQ" to "大疆 Mavic 4 Pro",
        "F8PJ" to "大疆 Mini 4K",
        "F8ZX" to "大疆 Agras T70",
        "F986" to "大疆 Mavic 4 Pro",
        "F9DE" to "大疆 Mini 5 Pro",
        "F9HE" to "大疆 Matrice 4T BD",
        "F9U0" to "大疆 Mavic 2",
        "FAE3" to "大疆 T100S",
        "FANL" to "大疆 Mini 5 Pro",
        "FB34" to "大疆 LITO X1",
        "G58O" to "大疆 精灵4",
        "GBVR" to "大疆 Mavic 2",
        "H5H0" to "大疆 Mavic Air 2",
        "H5HR" to "大疆 Mavic 2",
        "H8BR" to "大疆 Mavic 2",
        "H920" to "大疆 M300 RTK",
        "H9N0" to "大疆 M300 RTK",
        "HAV0" to "大疆 Mini 2",
        "HCD0" to "大疆 Mavic Air 2",
        "J1E0" to "大疆 Mavic Air 2",
        "J250" to "大疆 Mini 2",
        "J3NR" to "大疆 Mavic 2",
        "J480" to "大疆 Mini 2",
        "J7R0" to "大疆 Mavic Air 2",
        "JAE0" to "大疆 Mini 2",
        "JB70" to "大疆 Matrice 300 RTK",
        "JBK0" to "大疆 Mini 2",
        "K490" to "大疆 Matrice 300 RTK",
        "K5K0" to "大疆 Matrice 300 RTK",
        "K7Q0" to "大疆 M300 RTK",
        "K830" to "大疆 Matrice 300 RTK",
        "K860" to "大疆 Air 2S",
        "KAL0" to "大疆 Matrice 300 RTK",
        "KB70" to "大疆 Air 2S",
        "L290" to "大疆 Air 2S",
        "L2D0" to "大疆 Mini 2 SE",
        "L7C0" to "大疆 Air 2S",
        "N5E0" to "大疆 Mini 3",
        "NAW0" to "大疆 Mini 3",
        "P350" to "大疆 Mini 3"
    )

    fun model(id: String): String {
        if (id.length < 8) return ""
        val p = id.substring(4, 8).uppercase()
        return PMC_TABLE[p] ?: ""
    }
}
