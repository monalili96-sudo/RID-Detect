package com.findrid.app.vm

import android.annotation.SuppressLint
import android.app.Application
import android.content.Context
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.findrid.app.data.*
import com.findrid.app.model.*
import com.findrid.app.util.TtsHelper
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject
import kotlin.math.cos
import kotlin.math.sin

class MainViewModel(app: Application) : AndroidViewModel(app) {

    val repo = Repository(app)
    val ble = BleManager(app)
    val cloud = CloudClient()
    private val tts = TtsHelper(app)

    private val _settings = MutableStateFlow(repo.loadSettings())
    val settings: StateFlow<AppSettings> = _settings

    private val _whitelist = MutableStateFlow(repo.loadWhitelist())
    val whitelist: StateFlow<Set<String>> = _whitelist

    private val _boundRids = MutableStateFlow(repo.loadBoundRids())
    val boundRids: StateFlow<Set<String>> = _boundRids

    // 云端/蓝牙探测到的候选设备列表（用于“一键绑定”，未绑定前不会进入正式接收清单）
    private val _discoveredNodes = MutableStateFlow<List<ReceiverNode>>(emptyList())
    val discoveredNodes: StateFlow<List<ReceiverNode>> = _discoveredNodes

    // 蓝牙直连上了一个尚未绑定的设备 SN，弹窗询问用户是否绑定
    private val _pendingUnboundBleSn = MutableStateFlow<String?>(null)
    val pendingUnboundBleSn: StateFlow<String?> = _pendingUnboundBleSn

    private val _records = MutableStateFlow(repo.loadRecords())
    val records: StateFlow<List<SortieRecord>> = _records

    private val _targets = MutableStateFlow<List<RidTarget>>(emptyList())
    val targets: StateFlow<List<RidTarget>> = _targets

    private val _receivers = MutableStateFlow<List<ReceiverNode>>(emptyList())
    val receivers: StateFlow<List<ReceiverNode>> = _receivers

    // 默认锚点（西安长安区/或手机定位获取后自动替换）
    private val _myLat = MutableStateFlow(34.1578)
    val myLat: StateFlow<Double> = _myLat
    private val _myLon = MutableStateFlow(108.9022)
    val myLon: StateFlow<Double> = _myLon

    private val _mapFocus = MutableStateFlow<LatLng?>(null)
    val mapFocus: StateFlow<LatLng?> = _mapFocus

    private val _toast = MutableStateFlow<String?>(null)
    val toast: StateFlow<String?> = _toast

    private val targetMap = linkedMapOf<String, RidTarget>()
    private val receiverMap = linkedMapOf<String, ReceiverNode>()
    private var localBleSn = "RID-Probe"
    private var demoTick = 0

    init {
        ble.onLine = { line -> viewModelScope.launch { handleLine(line, fromCloud = false) } }
        cloud.onMessageLine = { line -> viewModelScope.launch { handleLine(line, fromCloud = true) } }
        cloud.onCloudSnapshot = { nodes, drones, allCloudNodes ->
            viewModelScope.launch { applyCloudSnapshot(nodes, drones, allCloudNodes) }
        }
        cloud.onCloudRecords = { cloudRecs ->
            viewModelScope.launch { mergeCloudRecords(cloudRecs) }
        }
        cloud.onTokenUpdated = { newToken ->
            viewModelScope.launch {
                updateSettings(_settings.value.copy(cloudToken = newToken))
            }
        }
        cloud.onCloudError = { err ->
            viewModelScope.launch { toast(err) }
        }

        // 把持久化已绑定的 RID SN 与过滤开关同步给云端客户端
        cloud.updateBindFilter(_boundRids.value, _settings.value.strictBindFilter)

        // 自动恢复主备双云连接（主用 CloudBase，连不上时自动切入备用 GCP）
        val st0 = _settings.value
        if (st0.cloudUrl.startsWith("ws")) {
            cloud.connect(st0.cloudUrl)
        } else if (st0.cloudUrl.startsWith("http") &&
            (st0.cloudToken.isNotBlank() || (st0.cloudUser.isNotBlank() && st0.cloudPass.isNotBlank()))
        ) {
            cloud.connect(st0.cloudUrl, st0.cloudUser, st0.cloudPass, st0.cloudToken, st0.cloudFallbackUrl)
        }

        // 监听蓝牙意外/离距断连，自动刷新云端让 4G 无缝接管已绑定模块
        viewModelScope.launch {
            var prev = ble.state.value
            ble.state.collect { st ->
                if (prev == BleManager.State.CONNECTED && st != BleManager.State.CONNECTED) {
                    var changed = false
                    receiverMap.entries.forEach { (k, v) ->
                        if (!v.isRemote && v.online) {
                            receiverMap[k] = v.copy(online = false, areaDesc = "蓝牙已断开 · 等待4G接管")
                            changed = true
                        }
                    }
                    if (changed) _receivers.value = receiverMap.values.sortedByDescending { it.online }
                    cloud.triggerImmediatePoll()
                }
                prev = st
            }
        }

        // 定时清理过期目标 + 推进演示模式
        viewModelScope.launch {
            while (true) {
                delay(1500)
                if (_settings.value.demoMode) {
                    stepDemo()
                }
                pruneTargets()
            }
        }
    }

    @SuppressLint("MissingPermission")
    fun startLocationUpdates() {
        try {
            val lm = getApplication<Application>().getSystemService(Context.LOCATION_SERVICE) as LocationManager
            val last = lm.getLastKnownLocation(LocationManager.GPS_PROVIDER)
                ?: lm.getLastKnownLocation(LocationManager.NETWORK_PROVIDER)
            if (last != null) {
                _myLat.value = last.latitude
                _myLon.value = last.longitude
            }
            val listener = object : LocationListener {
                override fun onLocationChanged(loc: Location) {
                    _myLat.value = loc.latitude
                    _myLon.value = loc.longitude
                }
            }
            if (lm.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 4000L, 5f, listener)
            }
            if (lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 8000L, 10f, listener)
            }
        } catch (_: Exception) {
        }
    }

    private fun isRidAllowed(snRaw: String, isDemo: Boolean = false): Boolean {
        if (isDemo || !_settings.value.strictBindFilter) return true
        val sn = SnUtil.normalize(snRaw)
        if (sn.isEmpty()) return false
        return _boundRids.value.contains(sn)
    }

    private fun handleLine(raw: String, fromCloud: Boolean) {
        val o = Protocol.parseLine(raw) ?: return
        when (o.optString("t")) {
            "d" -> handleDroneTarget(o, fromCloud)
            "s" -> handleDeviceStatus(o, fromCloud)
            "node" -> handleDeviceStatus(o, true)
            "sn" -> {
                val sn = SnUtil.normalize(o.optString("sn", ""))
                if (sn.isNotBlank()) {
                    localBleSn = sn
                    // 把蓝牙直连的模块列入候选清单
                    val cur = _discoveredNodes.value.toMutableList()
                    if (cur.none { it.sn == sn }) {
                        cur.add(0, ReceiverNode(sn = sn, isRemote = false, online = true, areaDesc = "本机蓝牙模块"))
                        _discoveredNodes.value = cur
                    }
                    if (_settings.value.strictBindFilter && !_boundRids.value.contains(sn)) {
                        _pendingUnboundBleSn.value = sn
                        toast("蓝牙模块 $sn 未绑定，请先绑定后接收信号")
                    } else {
                        ensureLocalBleNode()
                    }
                }
            }
            "r" -> {
                if (isRidAllowed(localBleSn)) handleFirmwareHistRecord(o)
            }
            "cloudcfg" -> {
                if (o.optBoolean("ok", true)) {
                    toast("模块已保存4G配置，后续断开蓝牙可走4G传输")
                }
            }
            "histclear" -> toast("固件内部历史已清空")
        }
    }

    private fun handleDroneTarget(o: JSONObject, fromCloud: Boolean) {
        val mac = o.optString("mac", "")
        val id = o.optString("id", "")
        val key = if (mac.isNotEmpty() && mac != "00:00:00:00:00:00") mac else id.ifEmpty { "unknown" }
        val prev = targetMap[key]
        val now = System.currentTimeMillis()
        val rxSn = SnUtil.normalize(o.optString("rx_sn", if (fromCloud) "FindRID-Cloud" else localBleSn))
        val isDemo = o.optString("src") == "demo" || rxSn.startsWith("FINDRID-S3-")
        if (!isRidAllowed(rxSn, isDemo)) return

        val nextTarget = Protocol.toTarget(o, prev?.history ?: emptyList(), rxSn).let { t ->
            val updatedHist = Protocol.trackHistory(t.history, prev?.lastSeen ?: 0L, t.lat, t.lon, now)
            val moved = if (prev != null && prev.validPos() && t.validPos()) {
                val d = GeoUtil.distM(prev.lat, prev.lon, t.lat, t.lon)
                if (d >= 2.0) prev.distM + d else prev.distM
            } else (prev?.distM ?: 0.0)

            t.copy(
                src = if (fromCloud && o.optString("src").isBlank()) "4G" else t.src,
                firstSeen = prev?.firstSeen ?: now,
                lastSeen = now,
                history = updatedHist,
                distM = moved
            )
        }

        val isNew = prev == null
        targetMap[key] = nextTarget
        _targets.value = targetMap.values.sortedByDescending { it.lastSeen }

        // 语音播报 & 告警（白名单跳过）
        val isWl = _whitelist.value.contains(nextTarget.id)
        if (!isWl && _settings.value.ttsEnabled) {
            val node = receiverMap[nextTarget.receiverSn]
            val rLat = if (node?.validPos() == true) node.lat else _myLat.value
            val rLon = if (node?.validPos() == true) node.lon else _myLon.value
            val muted = node?.muted == true
            if (!muted) tts.announceTarget(nextTarget, rLat, rLon)
        }
        if (isNew && !isWl && nextTarget.alt > _settings.value.highAltThresholdM && _settings.value.vibrateAlert) {
            vibrateOnce()
        }
    }

    private fun applyCloudSnapshot(
        nodes: List<ReceiverNode>,
        drones: List<CloudDroneItem>,
        allCloudNodes: List<ReceiverNode>
    ) {
        // 更新候选发现列表（供用户一键绑定）
        val bleOnly = _discoveredNodes.value.filter { !it.isRemote }
        _discoveredNodes.value = (bleOnly + allCloudNodes).distinctBy { it.sn }

        val aliases = repo.loadAliases()
        // 移除已不再存在于云端或被解绑的远程节点（保留本地 BLE 与演示节点）
        val remoteSns = nodes.map { it.sn }.toSet()
        receiverMap.entries.removeIf { it.value.isRemote && !it.value.sn.startsWith("FindRID-S3-") && !remoteSns.contains(it.key) }
        nodes.forEach { n ->
            val prev = receiverMap[n.sn]
            receiverMap[n.sn] = n.copy(
                alias = aliases[n.sn] ?: n.alias.ifBlank { prev?.alias ?: "" },
                muted = prev?.muted ?: false,
                followMap = prev?.followMap ?: false
            )
        }
        _receivers.value = receiverMap.values.sortedByDescending { it.online }

        val now = System.currentTimeMillis()
        drones.forEach { d ->
            val key = d.uaId
            val prev = targetMap[key]
            val modelName = PmcDb.model(d.uaId).ifBlank { uaTypeLabel(d.uaType) }
            val mergedHist = when {
                d.trackWgs84.size > 1 -> d.trackWgs84.takeLast(Protocol.HISTORY_MAX)
                else -> Protocol.trackHistory(
                    prev?.history ?: emptyList(),
                    prev?.lastSeen ?: 0L,
                    d.latWgs84,
                    d.lonWgs84,
                    now
                )
            }
            val moved = if (prev != null && prev.validPos() && !d.latWgs84.isNaN()) {
                val dist = GeoUtil.distM(prev.lat, prev.lon, d.latWgs84, d.lonWgs84)
                if (dist >= 2.0) prev.distM + dist else prev.distM
            } else {
                prev?.distM ?: 0.0
            }
            val target = RidTarget(
                key = key,
                mac = prev?.mac ?: "",
                id = d.uaId,
                uaType = d.uaType,
                model = modelName,
                lat = d.latWgs84,
                lon = d.lonWgs84,
                alt = d.alt,
                spd = d.speed,
                rssi = d.rssi,
                src = "4G云端",
                receiverSn = d.detectorSn.ifBlank { "FindRID-Cloud" },
                areaDesc = "云端实时态势 · ${d.detectorSn}",
                firstSeen = prev?.firstSeen ?: d.lastSeenMs,
                lastSeen = now,
                history = mergedHist,
                distM = moved
            )
            val isNew = prev == null
            targetMap[key] = target
            val isWl = _whitelist.value.contains(target.id)
            if (!isWl && _settings.value.ttsEnabled) {
                val node = receiverMap[target.receiverSn]
                val rLat = if (node?.validPos() == true) node.lat else _myLat.value
                val rLon = if (node?.validPos() == true) node.lon else _myLon.value
                if (node?.muted != true) tts.announceTarget(target, rLat, rLon)
            }
            if (isNew && !isWl && target.alt > _settings.value.highAltThresholdM && _settings.value.vibrateAlert) {
                vibrateOnce()
            }
        }
        _targets.value = targetMap.values.sortedByDescending { it.lastSeen }
    }

    private fun mergeCloudRecords(cloudRecs: List<SortieRecord>) {
        if (cloudRecs.isEmpty()) return
        val map = linkedMapOf<String, SortieRecord>()
        _records.value.forEach { map[it.key] = it }
        cloudRecs.forEach { map[it.key] = it }
        val sorted = map.values.sortedByDescending { it.lastSeen }
        _records.value = sorted
        repo.saveRecords(sorted)
    }

    private fun handleDeviceStatus(o: JSONObject, fromCloud: Boolean) {
        val sn = SnUtil.normalize(o.optString("sn", if (fromCloud) "FindRID-Cloud" else localBleSn))
        val isDemo = sn.startsWith("FINDRID-S3-")
        if (!isRidAllowed(sn, isDemo)) return
        val aliases = repo.loadAliases()
        val prev = receiverMap[sn]
        val lat = o.optDouble("lat", prev?.lat ?: _myLat.value)
        val lon = o.optDouble("lon", prev?.lon ?: _myLon.value)
        val node = ReceiverNode(
            sn = sn,
            alias = aliases[sn] ?: prev?.alias ?: "",
            isRemote = fromCloud,
            online = o.optBoolean("online", true),
            lat = lat,
            lon = lon,
            satCount = o.optInt("sat", prev?.satCount ?: 0),
            voltage = o.optDouble("bat", o.optDouble("v", prev?.voltage ?: 0.0)),
            signal4g = o.optInt("csq4g", prev?.signal4g ?: if (fromCloud) 4 else 0),
            bleRssi = o.optInt("rssi", ble.connectedRssi.value),
            areaDesc = o.optString("area", prev?.areaDesc ?: ""),
            muted = prev?.muted ?: false,
            followMap = prev?.followMap ?: false,
            lastSeen = System.currentTimeMillis()
        )
        receiverMap[sn] = node
        _receivers.value = receiverMap.values.sortedByDescending { it.online }
    }

    private fun ensureLocalBleNode() {
        val devName = ble.connectedName.value ?: return
        val sn = SnUtil.normalize(if (localBleSn != "RID-Probe") localBleSn else devName)
        if (!isRidAllowed(sn)) return
        val aliases = repo.loadAliases()
        val prev = receiverMap[sn]
        receiverMap[sn] = ReceiverNode(
            sn = sn,
            alias = aliases[sn] ?: prev?.alias ?: "",
            isRemote = false,
            online = true,
            lat = _myLat.value,
            lon = _myLon.value,
            satCount = prev?.satCount ?: 0,
            voltage = prev?.voltage ?: 3.92,
            bleRssi = ble.connectedRssi.value,
            areaDesc = "本机蓝牙直连",
            muted = prev?.muted ?: false,
            lastSeen = System.currentTimeMillis()
        )
        _receivers.value = receiverMap.values.toList()
    }

    private fun handleFirmwareHistRecord(o: JSONObject) {
        val id = o.optString("id", "")
        if (id.isBlank()) return
        val first = o.optLong("ts", System.currentTimeMillis() / 1000) * 1000L
        val last = o.optLong("last", first / 1000) * 1000L
        val rec = SortieRecord(
            key = "H_${id}_$first",
            id = id,
            model = PmcDb.model(id).ifBlank { uaTypeLabel(o.optInt("ua_type", 2)) },
            maxAlt = o.optDouble("max_alt", 0.0),
            distM = o.optDouble("dist", 0.0),
            lat = o.optDouble("lat", Double.NaN),
            lon = o.optDouble("lon", Double.NaN),
            firstSeen = first,
            lastSeen = last,
            src = "设备同步",
            receiverSn = SnUtil.normalize(localBleSn),
            fromHistorySync = true
        )
        mergeRecord(rec)
    }

    private fun pruneTargets() {
        val now = System.currentTimeMillis()
        val expired = targetMap.values.filter { now - it.lastSeen > Protocol.STALE_MS }
        if (expired.isNotEmpty()) {
            expired.forEach { t ->
                targetMap.remove(t.key)
                if (t.src != "demo") {
                    mergeRecord(
                        SortieRecord(
                            key = "R_${t.key}_${t.firstSeen / 1000}",
                            id = t.id.ifBlank { t.mac },
                            model = t.displayName,
                            regNo = t.regNo,
                            areaDesc = t.areaDesc.ifBlank { "未知区域" },
                            maxAlt = t.alt,
                            distM = t.distM,
                            lat = t.lat,
                            lon = t.lon,
                            opLat = t.opLat,
                            opLon = t.opLon,
                            firstSeen = t.firstSeen,
                            lastSeen = t.lastSeen,
                            src = t.src,
                            receiverSn = SnUtil.normalize(t.receiverSn)
                        )
                    )
                }
            }
            _targets.value = targetMap.values.sortedByDescending { it.lastSeen }
        }
    }

    private fun mergeRecord(rec: SortieRecord) {
        val list = _records.value.toMutableList()
        val idx = list.indexOfFirst { it.key == rec.key }
        if (idx >= 0) list[idx] = rec else list.add(0, rec)
        val sorted = list.sortedByDescending { it.lastSeen }
        _records.value = sorted
        repo.saveRecords(sorted)
    }

    // ---------------- 演示模式（复刻视频1/2实景，无硬件也可完整体验！） ----------------
    fun toggleDemoMode(enable: Boolean) {
        updateSettings(_settings.value.copy(demoMode = enable))
        if (enable) {
            demoTick = 0
            // 插入视频同款在线+离线节点
            receiverMap["FindRID-S3-1778"] = ReceiverNode(
                sn = "FindRID-S3-1778",
                isRemote = true,
                online = true,
                lat = _myLat.value,
                lon = _myLon.value,
                satCount = 15,
                voltage = 3.84,
                signal4g = 4,
                areaDesc = "当前位置部署点（演示）"
            )
            receiverMap["FindRID-S3-2EEC"] = ReceiverNode(
                sn = "FindRID-S3-2EEC",
                isRemote = true,
                online = false,
                lat = _myLat.value + 0.0085,
                lon = _myLon.value + 0.0110,
                satCount = 0,
                voltage = 3.65,
                signal4g = 0,
                areaDesc = "东侧备用哨点（离线演示）"
            )
            _receivers.value = receiverMap.values.toList()
            stepDemo()
            toast("已进入演示模式（模拟节点 + 无人机飞行）")
        } else {
            targetMap.keys.filter { it.startsWith("demo-") }.forEach { targetMap.remove(it) }
            receiverMap.remove("FindRID-S3-1778")
            receiverMap.remove("FindRID-S3-2EEC")
            _targets.value = targetMap.values.toList()
            _receivers.value = receiverMap.values.toList()
            toast("已退出演示模式")
        }
    }

    private fun stepDemo() {
        demoTick++
        val baseLat = _myLat.value
        val baseLon = _myLon.value
        val angle1 = demoTick * 0.14
        val lat1 = baseLat + 0.0005 + 0.004 * sin(angle1 * 0.4)
        val lon1 = baseLon - 0.0135 + 0.002 * cos(angle1 * 0.4)
        val d1 = JSONObject().apply {
            put("t", "d")
            put("mac", "demo-air3s")
            put("id", "1581F895C25180071PV7")
            put("reg", "UAS06155309")
            put("ua", "大疆 Air 3S")
            put("ua_type", 2)
            put("lat", lat1)
            put("lon", lon1)
            put("alt", 38.0 + (demoTick % 6))
            put("spd", 9.4)
            put("dir", (demoTick * 12) % 360)
            put("op_lat", baseLat - 0.0012)
            put("op_lon", baseLon - 0.0025)
            put("rssi", -64)
            put("src", "demo")
            put("rx_sn", "FindRID-S3-1778")
            put("area", "正西方向 · 演示空域")
        }
        handleDroneTarget(d1, fromCloud = true)
    }

    // ---------------- 交互动作 ----------------
    fun scanBle() {
        ble.startScan()
        toast("正在扫描附近 RID / FindRID 蓝牙设备...")
    }

    fun connectBle(dev: BleManager.ScannedDevice) {
        ble.connect(dev)
        localBleSn = dev.name
        viewModelScope.launch {
            delay(1200)
            if (ble.state.value == BleManager.State.CONNECTED) ensureLocalBleNode()
        }
        toast("正在连接 ${dev.name}...")
    }

    fun disconnectBle() {
        ble.disconnect()
        receiverMap.entries.removeIf { !it.value.isRemote }
        _receivers.value = receiverMap.values.toList()
        toast("已断开蓝牙模块")
    }

    fun toggleReceiverMute(sn: String) {
        val r = receiverMap[sn] ?: return
        receiverMap[sn] = r.copy(muted = !r.muted)
        _receivers.value = receiverMap.values.toList()
    }

    fun renameReceiver(sn: String, alias: String) {
        repo.saveAlias(sn, alias)
        val r = receiverMap[sn] ?: return
        receiverMap[sn] = r.copy(alias = alias)
        _receivers.value = receiverMap.values.toList()
    }

    fun focusMap(lat: Double, lon: Double) {
        _mapFocus.value = LatLng(lat, lon)
    }

    fun clearMapFocus() {
        _mapFocus.value = null
    }

    fun toggleWhitelist(id: String) {
        if (id.isBlank()) return
        val cur = _whitelist.value.toMutableSet()
        if (cur.contains(id)) {
            cur.remove(id)
            toast("已移出白名单")
        } else {
            cur.add(id)
            toast("已加入白名单（不再告警）")
        }
        _whitelist.value = cur
        repo.saveWhitelist(cur)
    }

    // ---------------- RID 侦测器绑定管理 ----------------
    fun bindRid(snRaw: String, alias: String = "") {
        val sn = SnUtil.normalize(snRaw)
        if (!SnUtil.isValidFormat(sn)) {
            toast("设备 SN 格式不正确（4~24 位字母/数字）")
            return
        }
        if (alias.isNotBlank()) repo.saveAlias(sn, alias.trim())
        val cur = _boundRids.value.toMutableSet()
        cur.add(sn)
        _boundRids.value = cur
        repo.saveBoundRids(cur)
        cloud.updateBindFilter(cur, _settings.value.strictBindFilter)

        if (_pendingUnboundBleSn.value == sn) {
            _pendingUnboundBleSn.value = null
            ensureLocalBleNode()
        }
        // 若当前正是通过蓝牙直连着该模块且 App 已配置云端账号，自动下发 4G 云端参数到模块 NVS
        if (ble.state.value == BleManager.State.CONNECTED && SnUtil.normalize(localBleSn) == sn) {
            pushCloudCfgToConnectedBle(quiet = true)
        }
        cloud.triggerImmediatePoll()
        val hint = if (SnUtil.isValidLuhnMod34(sn)) "" else "（自定义SN）"
        toast("已绑定 RID 设备：$sn$hint")
    }

    fun unbindRid(snRaw: String) {
        val sn = SnUtil.normalize(snRaw)
        val cur = _boundRids.value.toMutableSet()
        if (!cur.remove(sn)) return
        _boundRids.value = cur
        repo.saveBoundRids(cur)
        cloud.updateBindFilter(cur, _settings.value.strictBindFilter)

        if (_settings.value.strictBindFilter) {
            receiverMap.remove(sn)
            _receivers.value = receiverMap.values.sortedByDescending { it.online }
            targetMap.entries.removeIf { SnUtil.normalize(it.value.receiverSn) == sn }
            _targets.value = targetMap.values.sortedByDescending { it.lastSeen }
        }
        toast("已解绑 RID 设备：$sn")
    }

    fun toggleStrictBindFilter(enable: Boolean) {
        updateSettings(_settings.value.copy(strictBindFilter = enable))
        cloud.updateBindFilter(_boundRids.value, enable)
        if (enable) {
            val allowed = _boundRids.value
            receiverMap.entries.removeIf {
                !it.value.sn.startsWith("FindRID-S3-") && !allowed.contains(SnUtil.normalize(it.value.sn))
            }
            _receivers.value = receiverMap.values.sortedByDescending { it.online }
            targetMap.entries.removeIf {
                it.value.src != "demo" && !allowed.contains(SnUtil.normalize(it.value.receiverSn))
            }
            _targets.value = targetMap.values.sortedByDescending { it.lastSeen }
            toast("已开启严格绑定过滤：仅接收已绑定 RID 信号")
        } else {
            ensureLocalBleNode()
            toast("已关闭绑定过滤：接收账号下全部 RID 信号")
        }
        cloud.triggerImmediatePoll()
    }

    fun dismissPendingUnboundBle() {
        _pendingUnboundBleSn.value = null
    }

    fun deleteRecord(key: String) {
        val list = _records.value.filterNot { it.key == key }
        _records.value = list
        repo.saveRecords(list)
    }

    fun clearAllRecords() {
        _records.value = emptyList()
        repo.saveRecords(emptyList())
        toast("已清空扫描记录")
    }

    fun updateSettings(next: AppSettings) {
        _settings.value = next
        repo.saveSettings(next)
    }

    fun connectCloud(
        url: String,
        user: String = _settings.value.cloudUser,
        pass: String = _settings.value.cloudPass,
        fallbackUrl: String = _settings.value.cloudFallbackUrl
    ) {
        updateSettings(
            _settings.value.copy(
                cloudUrl = url.trim(),
                cloudFallbackUrl = fallbackUrl.trim(),
                cloudUser = user.trim(),
                cloudPass = pass,
                cloudToken = ""
            )
        )
        cloud.connect(url, user, pass, "", fallbackUrl)
        toast("正在连接主备云端服务器...")
    }

    fun disconnectCloud() {
        cloud.disconnect()
        updateSettings(_settings.value.copy(cloudToken = ""))
        receiverMap.entries.removeIf { it.value.isRemote && !it.value.sn.startsWith("FindRID-S3-") }
        _receivers.value = receiverMap.values.toList()
        toast("已断开云端连接")
    }

    private fun pushCloudCfgToConnectedBle(quiet: Boolean = false): Boolean {
        val st = _settings.value
        if (ble.state.value != BleManager.State.CONNECTED) return false
        if (!st.cloudUrl.startsWith("http") || st.cloudUser.isBlank() || st.cloudPass.isBlank()) {
            return false
        }
        ble.cmdCloudCfg(st.cloudUrl, st.cloudUser, st.cloudPass, st.cloudFallbackUrl)
        if (!quiet) toast("已通过蓝牙向模块下发 4G 云端配置")
        return true
    }

    fun syncToModules() {
        if (ble.state.value == BleManager.State.CONNECTED) {
            ble.cmdTime()
            ble.cmdHist()
            val pushedCloud = pushCloudCfgToConnectedBle(quiet = true)
            toast(
                if (pushedCloud) "已通过蓝牙同步校时、历史记录及 4G 云端配置"
                else "已通过蓝牙向识别模块同步校时与历史记录"
            )
        } else {
            toast("当前未连接本地蓝牙设备，请先在识别模块页连接")
        }
    }

    fun toast(msg: String) {
        _toast.value = msg
        viewModelScope.launch {
            delay(2500)
            if (_toast.value == msg) _toast.value = null
        }
    }

    private fun vibrateOnce() {
        try {
            val v = getApplication<Application>().getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator ?: return
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                v.vibrate(VibrationEffect.createOneShot(260, VibrationEffect.DEFAULT_AMPLITUDE))
            } else {
                @Suppress("DEPRECATION")
                v.vibrate(260)
            }
        } catch (_: Exception) {}
    }

    override fun onCleared() {
        ble.disconnect()
        cloud.disconnect()
        tts.shutdown()
    }
}
