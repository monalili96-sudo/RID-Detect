package com.findrid.app.data

import com.findrid.app.model.GeoUtil
import com.findrid.app.model.LatLng
import com.findrid.app.model.ReceiverNode
import com.findrid.app.model.SortieRecord
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.TimeUnit
import kotlin.math.abs

data class CloudDroneItem(
    val uaId: String,
    val uaType: Int,
    val detectorSn: String,
    val latWgs84: Double,
    val lonWgs84: Double,
    val alt: Double,
    val speed: Double,
    val rssi: Int,
    val lastSeenMs: Long,
    val trackWgs84: List<LatLng> = emptyList()
)

/**
 * 4G 云端接入客户端（双模兼容）：
 * 1) CloudBase HTTP REST 模式 (https://.../api): 登录鉴权 + /map/snapshot + /records + /track 轮询 + GCJ-02 还原 WGS-84
 * 2) 兼容自定义 WebSocket 推送 (ws:// 或 wss://)
 */
class CloudClient {

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .pingInterval(25, TimeUnit.SECONDS)
        .build()

    private val jsonMedia = "application/json; charset=utf-8".toMediaType()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _connected = MutableStateFlow(false)
    val connected: StateFlow<Boolean> = _connected

    private val _statusText = MutableStateFlow("未连接")
    val statusText: StateFlow<String> = _statusText

    private val _lastError = MutableStateFlow<String?>(null)
    val lastError: StateFlow<String?> = _lastError

    private var ws: WebSocket? = null
    private var pollJob: Job? = null

    private var httpPrimaryUrl: String = ""
    private var httpFallbackUrl: String = ""
    @Volatile
    private var usingFallback: Boolean = false
    private var httpBaseUrl: String = ""
    private var httpUser: String = ""
    private var httpPass: String = ""
    @Volatile
    private var primaryToken: String = ""
    @Volatile
    private var fallbackToken: String = ""
    @Volatile
    private var httpToken: String = ""
    @Volatile
    private var boundFilterSns: Set<String> = emptySet()
    @Volatile
    private var strictBindFilter: Boolean = true

    var onMessageLine: ((String) -> Unit)? = null
    // 参数: (按绑定过滤后的可见节点, 过滤后的实时无人机, 云端账号下发现的全部候选节点)
    var onCloudSnapshot: ((List<ReceiverNode>, List<CloudDroneItem>, List<ReceiverNode>) -> Unit)? = null
    var onCloudRecords: ((List<SortieRecord>) -> Unit)? = null
    var onTokenUpdated: ((String) -> Unit)? = null
    var onCloudError: ((String) -> Unit)? = null

    fun updateBindFilter(boundSns: Set<String>, strict: Boolean) {
        boundFilterSns = boundSns.map { it.trim().uppercase() }.toSet()
        strictBindFilter = strict
    }

    fun triggerImmediatePoll() {
        if (_connected.value && httpBaseUrl.isNotBlank() && httpToken.isNotBlank()) {
            scope.launch {
                if (fetchSnapshot()) fetchRecords()
            }
        }
    }

    fun connect(
        url: String,
        user: String = "",
        pass: String = "",
        savedToken: String = "",
        fallbackUrl: String = ""
    ) {
        disconnect()
        val u = url.trim().trimEnd('/')
        val u2 = fallbackUrl.trim().trimEnd('/')
        if (u.isEmpty()) return
        if (u.startsWith("ws://") || u.startsWith("wss://")) {
            connectWs(u)
        } else if (u.startsWith("http://") || u.startsWith("https://")) {
            connectHttp(u, user.trim(), pass, savedToken.trim(), u2)
        } else {
            _lastError.value = "地址须以 http://、https:// 或 ws:// 开头"
            _statusText.value = "地址无效"
            onCloudError?.invoke(_lastError.value!!)
        }
    }

    private fun connectWs(u: String) {
        _statusText.value = "连接 WS 中..."
        val req = Request.Builder().url(u).build()
        ws = client.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                _connected.value = true
                _lastError.value = null
                _statusText.value = "4G WS 已连接"
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                text.lines().forEach { line ->
                    val s = line.trim()
                    if (s.isNotEmpty()) onMessageLine?.invoke(s)
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                _connected.value = false
                _statusText.value = "WS 已断开"
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                _connected.value = false
                _lastError.value = t.message ?: "连接失败"
                _statusText.value = "连接失败"
            }
        })
    }

    private fun switchSlot(useFallback: Boolean) {
        usingFallback = useFallback && httpFallbackUrl.isNotBlank()
        httpBaseUrl = if (usingFallback) httpFallbackUrl else httpPrimaryUrl
        httpToken = if (usingFallback) fallbackToken else primaryToken
    }

    private fun probeHealth(baseUrl: String): Boolean {
        if (baseUrl.isBlank()) return false
        return try {
            val req = Request.Builder().url("$baseUrl/health").get().build()
            client.newBuilder()
                .connectTimeout(4, TimeUnit.SECONDS)
                .readTimeout(4, TimeUnit.SECONDS)
                .build()
                .newCall(req)
                .execute()
                .use { it.isSuccessful }
        } catch (_: Exception) {
            false
        }
    }

    private fun connectHttp(
        primaryUrl: String,
        user: String,
        pass: String,
        savedToken: String,
        fallbackUrl: String
    ) {
        httpPrimaryUrl = primaryUrl
        httpFallbackUrl = fallbackUrl
        httpUser = user
        httpPass = pass
        primaryToken = savedToken
        fallbackToken = ""
        switchSlot(false)
        _lastError.value = null
        _statusText.value = "正在登录主用 CloudBase..."

        pollJob = scope.launch {
            if (httpToken.isEmpty()) {
                var ok = performLogin()
                if (!ok && httpFallbackUrl.isNotBlank()) {
                    _statusText.value = "主用不可达，切到备用 GCP..."
                    switchSlot(true)
                    ok = performLogin()
                }
                if (!ok) return@launch
            }
            var tick = 0
            var failStreak = 0
            while (isActive) {
                // 在备用 GCP 运行时，每 60 秒（15 轮）探测一次主用 CloudBase /health，恢复后自动切回
                if (usingFallback && tick > 0 && tick % 15 == 0 && probeHealth(httpPrimaryUrl)) {
                    switchSlot(false)
                    failStreak = 0
                    if (httpToken.isEmpty()) performLogin()
                }
                val snapOk = fetchSnapshot()
                if (snapOk) {
                    failStreak = 0
                    if (tick % 4 == 0) fetchRecords()
                } else {
                    failStreak++
                    if (!usingFallback && httpFallbackUrl.isNotBlank() && failStreak >= 2) {
                        _statusText.value = "主用连接异常，切到备用 GCP..."
                        switchSlot(true)
                        failStreak = 0
                        if (httpToken.isEmpty() || performLogin()) {
                            fetchSnapshot()
                        }
                    } else if (usingFallback && failStreak >= 3) {
                        switchSlot(false)
                        failStreak = 0
                    }
                }
                tick++
                delay(4000L)
            }
        }
    }

    private fun performLogin(): Boolean {
        if (httpUser.isBlank() || httpPass.isBlank()) {
            val msg = "请填写 CloudBase 用户名和密码"
            _connected.value = false
            _lastError.value = msg
            _statusText.value = msg
            onCloudError?.invoke(msg)
            return false
        }
        return try {
            val payload = JSONObject().apply {
                put("username", httpUser)
                put("password", httpPass)
                put("client_type", "mp")
            }.toString()
            val req = Request.Builder()
                .url("$httpBaseUrl/auth/login")
                .post(payload.toRequestBody(jsonMedia))
                .build()
            client.newCall(req).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                val obj = try { JSONObject(raw) } catch (_: Exception) { JSONObject() }
                if (resp.isSuccessful && obj.optString("token").isNotBlank()) {
                    httpToken = obj.optString("token")
                    if (usingFallback) fallbackToken = httpToken else primaryToken = httpToken
                    _connected.value = true
                    _lastError.value = null
                    val role = obj.optString("role", "")
                    val cloudTag = if (usingFallback) "备用GCP" else "CloudBase"
                    _statusText.value = if (role.isNotBlank()) "$cloudTag ($role)" else "$cloudTag 已连"
                    if (!usingFallback) onTokenUpdated?.invoke(httpToken)
                    true
                } else {
                    val msg = obj.optString("message").ifBlank { "登录失败 HTTP ${resp.code}" }
                    _connected.value = false
                    _lastError.value = msg
                    _statusText.value = msg
                    onCloudError?.invoke(msg)
                    false
                }
            }
        } catch (e: Exception) {
            val msg = "网络异常: ${e.message ?: "无法连接"}"
            _connected.value = false
            _lastError.value = msg
            _statusText.value = "连接失败"
            onCloudError?.invoke(msg)
            false
        }
    }

    private fun fetchAuthedGet(pathWithQuery: String): JSONObject? {
        if (httpToken.isEmpty() && !performLogin()) return null
        val req = Request.Builder()
            .url("$httpBaseUrl$pathWithQuery")
            .header("x-token", httpToken)
            .get()
            .build()
        return client.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            val obj = try { JSONObject(raw) } catch (_: Exception) { null }
            if (resp.code == 401 || obj?.optInt("code") == 10401) {
                httpToken = ""
                if (usingFallback) fallbackToken = "" else {
                    primaryToken = ""
                    onTokenUpdated?.invoke("")
                }
                if (httpUser.isNotBlank() && httpPass.isNotBlank() && performLogin()) {
                    val retryReq = Request.Builder()
                        .url("$httpBaseUrl$pathWithQuery")
                        .header("x-token", httpToken)
                        .get()
                        .build()
                    client.newCall(retryReq).execute().use { r2 ->
                        val raw2 = r2.body?.string().orEmpty()
                        if (r2.isSuccessful) try { JSONObject(raw2) } catch (_: Exception) { null } else null
                    }
                } else {
                    _connected.value = false
                    _lastError.value = "登录已过期，请重新连接"
                    _statusText.value = "登录已过期"
                    null
                }
            } else if (resp.isSuccessful && obj != null) {
                _connected.value = true
                _lastError.value = null
                obj
            } else {
                null
            }
        }
    }

    private fun fetchSnapshot(): Boolean {
        return try {
            val obj = fetchAuthedGet("/map/snapshot?aging_minutes=30") ?: return false
            val serverNowMs = parseIsoMs(obj.optString("server_time")).let { if (it > 0) it else System.currentTimeMillis() }

            val detArr = obj.optJSONArray("detectors") ?: JSONArray()
            val allNodes = mutableListOf<ReceiverNode>()
            for (i in 0 until detArr.length()) {
                val d = detArr.optJSONObject(i) ?: continue
                val sn = d.optString("sn").trim().uppercase()
                if (sn.isBlank()) continue
                val gLat = d.optDouble("lat", Double.NaN)
                val gLon = d.optDouble("lon", Double.NaN)
                val wgs = GeoUtil.gcj02ToWgs84(gLat, gLon)
                val batVal = if (d.isNull("battery")) null else d.optInt("battery", -1).takeIf { it >= 0 }
                val estVolt = when {
                    batVal == null -> 0.0
                    batVal > 100 -> batVal / 1000.0
                    else -> 3.40 + (batVal.coerceIn(0, 100) * 0.80 / 100.0)
                }
                val online = d.optBoolean("online", false)
                allNodes.add(
                    ReceiverNode(
                        sn = sn,
                        alias = d.optString("name", ""),
                        isRemote = true,
                        online = online,
                        lat = wgs.lat,
                        lon = wgs.lon,
                        satCount = if (online && wgs.lat != 0.0 && !wgs.lat.isNaN()) 12 else 0,
                        voltage = estVolt,
                        batteryPct = if (batVal != null && batVal <= 100) batVal else null,
                        signal4g = if (online) 4 else 0,
                        areaDesc = d.optString("model", "H589") + " · CloudBase 4G",
                        lastSeen = parseIsoMs(d.optString("last_seen_at")).let { if (it > 0) it else System.currentTimeMillis() }
                    )
                )
            }

            val strict = strictBindFilter
            val allowedSns = boundFilterSns
            val visibleNodes = if (strict) allNodes.filter { allowedSns.contains(it.sn) } else allNodes

            val tgtArr = obj.optJSONArray("targets") ?: JSONArray()
            val drones = mutableListOf<CloudDroneItem>()
            for (i in 0 until tgtArr.length()) {
                val t = tgtArr.optJSONObject(i) ?: continue
                val uaId = t.optString("ua_id")
                val sn = t.optString("detector_sn").trim().uppercase()
                if (uaId.isBlank()) continue
                // 严格绑定过滤：未绑定 RID 设备推送的目标直接忽略，且不请求航迹接口
                if (strict && !allowedSns.contains(sn)) continue
                val lastMs = parseIsoMs(t.optString("last_seen_at")).let { if (it > 0) it else serverNowMs }
                // 仅把最近 90 秒内上报过的目标作为实时空中目标，历史架次交由 /records 展示
                if (serverNowMs - lastMs > 90_000L) continue
                val gLat = t.optDouble("lat", Double.NaN)
                val gLon = t.optDouble("lon", Double.NaN)
                val wgs = GeoUtil.gcj02ToWgs84(gLat, gLon)
                val track = if (sn.isNotBlank()) fetchTrack(sn, uaId) else emptyList()
                drones.add(
                    CloudDroneItem(
                        uaId = uaId,
                        uaType = t.optInt("ua_type", 2),
                        detectorSn = sn,
                        latWgs84 = wgs.lat,
                        lonWgs84 = wgs.lon,
                        alt = t.optDouble("alt", 0.0),
                        speed = t.optDouble("speed", 0.0),
                        rssi = t.optInt("rssi", -80),
                        lastSeenMs = lastMs,
                        trackWgs84 = track
                    )
                )
            }

            val cloudName = if (usingFallback) "备用GCP" else "CloudBase"
            val onlineN = visibleNodes.count { it.online }
            _statusText.value = if (strict) {
                "$cloudName 已连 (已绑定${visibleNodes.size}台 · 在线${onlineN}台)"
            } else {
                "$cloudName 在线 ($onlineN/${visibleNodes.size}台)"
            }
            onCloudSnapshot?.invoke(visibleNodes, drones, allNodes)
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun fetchTrack(sn: String, uaId: String): List<LatLng> {
        return try {
            val obj = fetchAuthedGet("/track?sn=$sn&ua_id=$uaId&limit=80") ?: return emptyList()
            val arr = obj.optJSONArray("points") ?: return emptyList()
            val out = mutableListOf<LatLng>()
            for (i in 0 until arr.length()) {
                val p = arr.optJSONObject(i) ?: continue
                val gLat = p.optDouble("lat", Double.NaN)
                val gLon = p.optDouble("lon", Double.NaN)
                if (!gLat.isNaN() && !gLon.isNaN() && (abs(gLat) > 0.001 || abs(gLon) > 0.001)) {
                    out.add(GeoUtil.gcj02ToWgs84(gLat, gLon))
                }
            }
            out
        } catch (_: Exception) {
            emptyList()
        }
    }

    private fun fetchRecords() {
        try {
            val obj = fetchAuthedGet("/records?page=1&page_size=60&sort=server_ts&order=desc") ?: return
            val strict = strictBindFilter
            val allowedSns = boundFilterSns
            val arr = obj.optJSONArray("records") ?: return
            val out = mutableListOf<SortieRecord>()
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                val uaId = r.optString("ua_id")
                if (uaId.isBlank()) continue
                val sn = r.optString("detector_sn", "CloudBase").trim().uppercase()
                if (strict && !allowedSns.contains(sn)) continue
                val ts = parseIsoMs(r.optString("server_ts")).let { if (it > 0) it else System.currentTimeMillis() }
                val upd = parseIsoMs(r.optString("updated_at")).let { if (it > 0) it else ts }

                val wLat = r.optDouble("lat_wgs84", Double.NaN)
                val wLon = r.optDouble("lon_wgs84", Double.NaN)
                val gLat = r.optDouble("lat", Double.NaN)
                val gLon = r.optDouble("lon", Double.NaN)
                val pos = if (!wLat.isNaN() && !wLon.isNaN() && (abs(wLat) > 0.001 || abs(wLon) > 0.001)) {
                    LatLng(wLat, wLon)
                } else {
                    GeoUtil.gcj02ToWgs84(gLat, gLon)
                }

                val uaType = r.optInt("ua_type", 2)
                val modelName = PmcDb.model(uaId).ifBlank {
                    com.findrid.app.model.uaTypeLabel(uaType)
                }
                val idNum = r.optLong("id", ts)
                out.add(
                    SortieRecord(
                        key = "CB_${sn}_${uaId}_$idNum",
                        id = uaId,
                        model = modelName,
                        areaDesc = "云端站点 $sn",
                        maxAlt = r.optDouble("alt", 0.0),
                        distM = 0.0,
                        lat = pos.lat,
                        lon = pos.lon,
                        firstSeen = ts,
                        lastSeen = upd,
                        src = "4G云端",
                        receiverSn = sn,
                        fromHistorySync = true
                    )
                )
            }
            if (out.isNotEmpty()) onCloudRecords?.invoke(out)
        } catch (_: Exception) {
        }
    }

    fun send(text: String) {
        ws?.send(text)
    }

    fun disconnect() {
        pollJob?.cancel()
        pollJob = null
        try { ws?.close(1000, "bye") } catch (_: Exception) {}
        ws = null
        _connected.value = false
        _statusText.value = "未连接"
    }

    private fun parseIsoMs(raw: String): Long {
        if (raw.isBlank() || raw == "null") return 0L
        return try {
            // 兼容 2026-10-01T14:09:57.324Z 或 2026-10-01 22:09:57.324583+08
            val normalized = raw.trim().replace(' ', 'T')
            val hasOffset = normalized.endsWith("Z") || normalized.contains("+")
            val core = normalized
                .substringBefore('.')
                .substringBefore('Z')
                .substringBefore('+')
            val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US)
            sdf.timeZone = if (raw.contains("+08")) TimeZone.getTimeZone("GMT+8") else TimeZone.getTimeZone("UTC")
            val base = sdf.parse(core)?.time ?: 0L
            if (hasOffset || base > 0) base else 0L
        } catch (_: Exception) {
            0L
        }
    }
}
