package com.findrid.app.data

import android.content.Context
import com.findrid.app.model.*
import org.json.JSONArray
import org.json.JSONObject

class Repository(ctx: Context) {
    private val sp = ctx.getSharedPreferences("findrid_prefs", Context.MODE_PRIVATE)

    fun loadSettings(): AppSettings = AppSettings(
        themeMode = ThemeMode.values().getOrElse(sp.getInt("theme", 0)) { ThemeMode.SYSTEM },
        mapLayer = MapLayerType.values().getOrElse(sp.getInt("layer", 0)) { MapLayerType.STANDARD },
        showTrack = sp.getBoolean("track", true),
        zoneRadiusM = sp.getInt("radius", 1000),
        highAltThresholdM = sp.getInt("high_alt", 120),
        ttsEnabled = sp.getBoolean("tts", true),
        vibrateAlert = sp.getBoolean("vibrate", true),
        cloudUrl = sp.getString(
            "cloud_url",
            "https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api"
        ) ?: "https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api",
        cloudFallbackUrl = sp.getString(
            "cloud_fallback_url",
            "http://<YOUR_GCP_SERVER_IP>/api"
        ) ?: "http://<YOUR_GCP_SERVER_IP>/api",
        cloudUser = sp.getString("cloud_user", "<YOUR_CLOUD_USER>") ?: "<YOUR_CLOUD_USER>",
        cloudPass = sp.getString("cloud_pass", "<YOUR_CLOUD_PASSWORD>") ?: "<YOUR_CLOUD_PASSWORD>",
        cloudToken = sp.getString("cloud_token", "") ?: "",
        strictBindFilter = sp.getBoolean("strict_bind_filter", true),
        demoMode = sp.getBoolean("demo", false)
    )

    fun saveSettings(s: AppSettings) {
        sp.edit()
            .putInt("theme", s.themeMode.ordinal)
            .putInt("layer", s.mapLayer.ordinal)
            .putBoolean("track", s.showTrack)
            .putInt("radius", s.zoneRadiusM)
            .putInt("high_alt", s.highAltThresholdM)
            .putBoolean("tts", s.ttsEnabled)
            .putBoolean("vibrate", s.vibrateAlert)
            .putString("cloud_url", s.cloudUrl)
            .putString("cloud_fallback_url", s.cloudFallbackUrl)
            .putString("cloud_user", s.cloudUser)
            .putString("cloud_pass", s.cloudPass)
            .putString("cloud_token", s.cloudToken)
            .putBoolean("strict_bind_filter", s.strictBindFilter)
            .putBoolean("demo", s.demoMode)
            .apply()
    }

    fun loadBoundRids(): Set<String> =
        (sp.getStringSet("bound_rids", emptySet()) ?: emptySet())
            .map { it.trim().uppercase() }
            .filter { it.isNotEmpty() }
            .toSet()

    fun saveBoundRids(set: Set<String>) {
        val clean = set.map { it.trim().uppercase() }.filter { it.isNotEmpty() }.toSet()
        sp.edit().putStringSet("bound_rids", clean).apply()
    }

    fun loadWhitelist(): Set<String> =
        sp.getStringSet("whitelist", emptySet())?.toSet() ?: emptySet()

    fun saveWhitelist(set: Set<String>) {
        sp.edit().putStringSet("whitelist", set).apply()
    }

    fun loadAliases(): Map<String, String> {
        val raw = sp.getString("aliases", "{}") ?: "{}"
        val out = mutableMapOf<String, String>()
        try {
            val o = JSONObject(raw)
            o.keys().forEach { k -> out[k] = o.optString(k) }
        } catch (_: Exception) {}
        return out
    }

    fun saveAlias(sn: String, alias: String) {
        val map = loadAliases().toMutableMap()
        if (alias.isBlank()) map.remove(sn) else map[sn] = alias
        sp.edit().putString("aliases", JSONObject(map as Map<*, *>).toString()).apply()
    }

    fun loadRecords(): List<SortieRecord> {
        val raw = sp.getString("records", "[]") ?: "[]"
        val out = mutableListOf<SortieRecord>()
        try {
            val arr = JSONArray(raw)
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                out.add(
                    SortieRecord(
                        key = o.optString("key"),
                        id = o.optString("id"),
                        model = o.optString("model"),
                        regNo = o.optString("regNo"),
                        areaDesc = o.optString("areaDesc"),
                        maxAlt = o.optDouble("maxAlt", 0.0),
                        distM = o.optDouble("distM", 0.0),
                        lat = o.optDouble("lat", Double.NaN),
                        lon = o.optDouble("lon", Double.NaN),
                        opLat = o.optDouble("opLat", Double.NaN),
                        opLon = o.optDouble("opLon", Double.NaN),
                        firstSeen = o.optLong("firstSeen"),
                        lastSeen = o.optLong("lastSeen"),
                        src = o.optString("src", "ble"),
                        receiverSn = o.optString("rxSn", ""),
                        fromHistorySync = o.optBoolean("sync", false)
                    )
                )
            }
        } catch (_: Exception) {}
        return out.sortedByDescending { it.lastSeen }
    }

    fun saveRecords(list: List<SortieRecord>) {
        val trimmed = list.sortedByDescending { it.lastSeen }.take(300)
        val arr = JSONArray()
        trimmed.forEach { r ->
            arr.put(JSONObject().apply {
                put("key", r.key)
                put("id", r.id)
                put("model", r.model)
                put("regNo", r.regNo)
                put("areaDesc", r.areaDesc)
                put("maxAlt", r.maxAlt)
                put("distM", r.distM)
                if (!r.lat.isNaN()) put("lat", r.lat)
                if (!r.lon.isNaN()) put("lon", r.lon)
                if (!r.opLat.isNaN()) put("opLat", r.opLat)
                if (!r.opLon.isNaN()) put("opLon", r.opLon)
                put("firstSeen", r.firstSeen)
                put("lastSeen", r.lastSeen)
                put("src", r.src)
                put("rxSn", r.receiverSn)
                put("sync", r.fromHistorySync)
            })
        }
        sp.edit().putString("records", arr.toString()).apply()
    }

    fun exportCsv(records: List<SortieRecord>, wl: Set<String>): String {
        val sb = StringBuilder("\uFEFF")
        sb.append("机型,序列号,实名登记号,位置,最高高度(m),航程(m),首次发现,最后发现,来源,白名单\n")
        records.forEach { r ->
            val isWl = if (wl.contains(r.id)) "是" else "否"
            sb.append("\"${r.model}\",\"${r.id}\",\"${r.regNo}\",\"${r.areaDesc}\",")
            sb.append("${r.maxAlt.toInt()},${r.distM.toInt()},")
            sb.append("\"${Protocol.formatDateTime(r.firstSeen)}\",\"${Protocol.formatDateTime(r.lastSeen)}\",")
            sb.append("\"${r.src}\",$isWl\n")
        }
        return sb.toString()
    }
}
