package com.findrid.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.findrid.app.model.ReceiverNode
import com.findrid.app.ui.theme.LocalRidColors
import com.findrid.app.vm.MainViewModel

/**
 * 识别模块 Tab —— 1:1 复刻视频 FindRID 模块列表 + 蓝牙/4G 双模添加
 * 上半部展示多模块部署地图（在线蓝圈 / 离线灰圈）
 * 下半部列出全部模块：SN · 4G/BLE图标 · 卫星数 · 电压 · 地址 · 静音/播报按钮
 */
@Composable
fun ReceiverTab(vm: MainViewModel) {
    val c = LocalRidColors.current
    val list by vm.receivers.collectAsState()
    val settings by vm.settings.collectAsState()
    val myLat by vm.myLat.collectAsState()
    val myLon by vm.myLon.collectAsState()
    val focus by vm.mapFocus.collectAsState()
    val bleState by vm.ble.state.collectAsState()
    val bleDevs by vm.ble.devices.collectAsState()
    val cloudOk by vm.cloud.connected.collectAsState()
    val cloudStatus by vm.cloud.statusText.collectAsState()
    val boundRids by vm.boundRids.collectAsState()
    val discoveredNodes by vm.discoveredNodes.collectAsState()

    var showAddDialog by remember { mutableStateOf(false) }
    var showServerDialog by remember { mutableStateOf(false) }
    var showBindDialog by remember { mutableStateOf(false) }
    var renameTarget by remember { mutableStateOf<ReceiverNode?>(null) }

    val onlineCount = list.count { it.online }

    Column(Modifier.fillMaxSize().background(c.bg)) {
        // 上半部：识别模块部署分布地图
        Box(Modifier.fillMaxWidth().weight(0.45f)) {
            FindRidMap(
                centerLat = myLat,
                centerLon = myLon,
                focusTarget = focus,
                layer = settings.mapLayer,
                myLat = myLat,
                myLon = myLon,
                receivers = list,
                targets = emptyList(),
                whitelist = emptySet(),
                zoneRadiusM = settings.zoneRadiusM,
                showTrack = false,
                modifier = Modifier.fillMaxSize()
            )
            // 左上标题浮层
            Row(
                Modifier
                    .statusBarsPadding()
                    .padding(12.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(c.card.copy(alpha = 0.92f))
                    .border(1.dp, c.border, RoundedCornerShape(12.dp))
                    .padding(horizontal = 12.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                StatusDot(onlineCount > 0 || cloudOk)
                Text(
                    if (cloudOk) cloudStatus else if (bleState.name == "CONNECTED") "本地蓝牙已连" else "离线/本地模式",
                    color = c.textHi, fontSize = 12.sp, fontWeight = FontWeight.Medium
                )
            }
        }

        // 下半部：模块列表
        Column(
            Modifier
                .fillMaxWidth()
                .weight(0.55f)
                .clip(RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
                .background(c.card)
                .border(1.dp, c.border, RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
        ) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "识别模块（在线 $onlineCount 台）",
                        color = c.textHi, fontSize = 16.sp, fontWeight = FontWeight.Bold
                    )
                    Text(
                        if (settings.strictBindFilter) "已绑定 ${boundRids.size} 台 · 仅接收已绑定 RID 信号"
                        else "未限制绑定 · 接收账号下全部 RID 信号",
                        color = c.textLow, fontSize = 11.sp
                    )
                }
                Row(
                    Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (settings.strictBindFilter) c.safeGreen.copy(alpha = 0.14f) else c.cardAlt)
                        .border(
                            1.dp,
                            if (settings.strictBindFilter) c.safeGreen.copy(alpha = 0.5f) else c.border,
                            RoundedCornerShape(10.dp)
                        )
                        .clickable { showBindDialog = true }
                        .padding(horizontal = 10.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Icon(
                        Icons.Default.Link,
                        null,
                        tint = if (settings.strictBindFilter) c.safeGreen else c.textMid,
                        modifier = Modifier.size(16.dp)
                    )
                    Text(
                        "绑定(${boundRids.size})",
                        color = if (settings.strictBindFilter) c.safeGreen else c.textMid,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Spacer(Modifier.width(8.dp))
                Box(
                    Modifier
                        .size(36.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(c.brandSoft)
                        .border(1.dp, c.brand.copy(alpha = 0.5f), RoundedCornerShape(10.dp))
                        .clickable { showAddDialog = true },
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Default.Add, null, tint = c.brand, modifier = Modifier.size(22.dp))
                }
            }

            if (list.isEmpty()) {
                Box(Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Icon(Icons.Default.Sensors, null, tint = c.textLow, modifier = Modifier.size(44.dp))
                        Text(
                            if (settings.strictBindFilter && boundRids.isEmpty()) "尚未绑定任何 RID 设备"
                            else "暂无识别模块",
                            color = c.textMid, fontSize = 14.sp, fontWeight = FontWeight.Medium
                        )
                        if (settings.strictBindFilter && boundRids.isEmpty()) {
                            Text(
                                "已开启绑定过滤：请先绑定您的 RID 设备序列号（如 CY2608010001），App 才会接收对应模块推送的信号。",
                                color = c.textLow, fontSize = 11.sp
                            )
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { showBindDialog = true }) {
                                Icon(Icons.Default.Link, null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("绑定 RID 设备")
                            }
                            OutlinedButton(onClick = { showAddDialog = true }) {
                                Icon(Icons.Default.BluetoothSearching, null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("蓝牙 / 4G 接入")
                            }
                        }
                    }
                }
            } else {
                LazyColumn(
                    contentPadding = PaddingValues(start = 12.dp, end = 12.dp, bottom = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(list, key = { it.sn }) { node ->
                        ReceiverCard(
                            node = node,
                            onLocate = {
                                if (node.validPos()) vm.focusMap(node.lat, node.lon)
                            },
                            onToggleMute = { vm.toggleReceiverMute(node.sn) },
                            onRename = { renameTarget = node },
                            onDisconnect = if (!node.isRemote) { { vm.disconnectBle() } } else null,
                            onUnbind = if (boundRids.contains(node.sn)) { { vm.unbindRid(node.sn) } } else null
                        )
                    }
                }
            }
        }
    }

    // 添加模块弹窗（蓝牙扫描 + 4G服务器双入口）
    if (showAddDialog) {
        AlertDialog(
            onDismissRequest = { showAddDialog = false },
            title = { Text("添加识别模块", fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { vm.scanBle() },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Icon(Icons.Default.BluetoothSearching, null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp))
                        Text(
                            if (bleState.name == "SCANNING") "正在扫描蓝牙设备..."
                            else "本地蓝牙扫描 (RID- / RID Detect)"
                        )
                    }
                    if (bleDevs.isNotEmpty()) {
                        Column(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(c.cardAlt)
                                .border(1.dp, c.border, RoundedCornerShape(10.dp))
                                .padding(6.dp)
                        ) {
                            bleDevs.forEach { item ->
                                Row(
                                    Modifier
                                        .fillMaxWidth()
                                        .clickable { vm.connectBle(item); showAddDialog = false }
                                        .padding(horizontal = 8.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(Icons.Default.Bluetooth, null, tint = c.brand, modifier = Modifier.size(18.dp))
                                    Spacer(Modifier.width(8.dp))
                                    Column(Modifier.weight(1f)) {
                                        Text(item.name, color = c.textHi, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                        Text(item.device.address, color = c.textLow, fontSize = 10.sp)
                                    }
                                    Text("${item.rssi} dBm", color = c.safeGreen, fontSize = 11.sp)
                                }
                            }
                        }
                    } else if (bleState.name == "SCANNING") {
                        Text("请确保手机蓝牙和位置开关已打开，设备广播名称以 RID 或 RID Detect 开头。", color = c.textLow, fontSize = 11.sp)
                    }
                    HorizontalDivider()
                    OutlinedButton(
                        onClick = { showAddDialog = false; showServerDialog = true },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Icon(Icons.Default.CloudQueue, null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp))
                        Text("连接 4G 云端服务器")
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { vm.stopScanIfNeeded(); showAddDialog = false }) { Text("关闭") }
            }
        )
    }

    // 4G 云端服务器配置弹窗 (主用国内 CloudBase + 备用 Google Cloud 自动灾备切换)
    if (showServerDialog) {
        var urlInput by remember {
            mutableStateOf(
                settings.cloudUrl.ifBlank {
                    "https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api"
                }
            )
        }
        var fallbackInput by remember {
            mutableStateOf(
                settings.cloudFallbackUrl.ifBlank { "http://<YOUR_GCP_SERVER_IP>/api" }
            )
        }
        var userInput by remember { mutableStateOf(settings.cloudUser.ifBlank { "<YOUR_CLOUD_USER>" }) }
        var passInput by remember { mutableStateOf(settings.cloudPass.ifBlank { "<YOUR_CLOUD_PASSWORD>" }) }
        val isHttp = urlInput.trim().startsWith("http")
        AlertDialog(
            onDismissRequest = { showServerDialog = false },
            title = { Text("连接 4G 主备云端服务器") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("主用国内 CloudBase，连不上时自动切换备用 GCP (<YOUR_GCP_SERVER_IP>)；双端共用同一套账号", color = c.textLow, fontSize = 11.sp)
                    OutlinedTextField(
                        value = urlInput,
                        onValueChange = { urlInput = it },
                        label = { Text("主用地址 (CloudBase / WS)") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (isHttp) {
                        OutlinedTextField(
                            value = fallbackInput,
                            onValueChange = { fallbackInput = it },
                            label = { Text("备用地址 (GCP 灾备，可留空)") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedTextField(
                            value = userInput,
                            onValueChange = { userInput = it },
                            label = { Text("云端用户名") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedTextField(
                            value = passInput,
                            onValueChange = { passInput = it },
                            label = { Text("密码") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                    if (cloudOk) {
                        TextButton(onClick = { vm.disconnectCloud(); showServerDialog = false }) {
                            Text("断开当前云端连接", color = c.warnRed, fontSize = 12.sp)
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { vm.connectCloud(urlInput, userInput, passInput, fallbackInput); showServerDialog = false }) { Text("连接") }
            },
            dismissButton = {
                TextButton(onClick = { showServerDialog = false }) { Text("取消") }
            }
        )
    }

    // RID 设备绑定管理弹窗（绑定了哪些 RID，App 就只接收这些 RID 的信号）
    if (showBindDialog) {
        var snInput by remember { mutableStateOf("") }
        var aliasInput by remember { mutableStateOf("") }
        val candidates = discoveredNodes.filter { !boundRids.contains(it.sn) }
        AlertDialog(
            onDismissRequest = { showBindDialog = false },
            title = { Text("RID 设备绑定管理", fontWeight = FontWeight.Bold) },
            text = {
                Column(
                    Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(c.cardAlt)
                            .border(1.dp, c.border, RoundedCornerShape(10.dp))
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text("只接收已绑定 RID 信号", color = c.textHi, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                            Text("开启后自动拦截未绑定模块推送的数据与告警", color = c.textLow, fontSize = 10.sp)
                        }
                        Switch(
                            checked = settings.strictBindFilter,
                            onCheckedChange = { vm.toggleStrictBindFilter(it) }
                        )
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedTextField(
                            value = snInput,
                            onValueChange = { snInput = it.uppercase() },
                            label = { Text("输入 RID SN (如 CY2608010001)") },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        Button(onClick = {
                            if (snInput.isNotBlank()) {
                                vm.bindRid(snInput, aliasInput)
                                snInput = ""
                                aliasInput = ""
                            }
                        }) { Text("绑定") }
                    }
                    OutlinedTextField(
                        value = aliasInput,
                        onValueChange = { aliasInput = it },
                        label = { Text("备注名称（可选，如 东门1号哨）") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )

                    Text("已绑定 RID（${boundRids.size} 台）", color = c.textMid, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    if (boundRids.isEmpty()) {
                        Text("暂无已绑定设备，请在上方输入 SN 或从下方发现列表中一键绑定。", color = c.textLow, fontSize = 11.sp)
                    } else {
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            boundRids.sorted().forEach { sn ->
                                Row(
                                    Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(8.dp))
                                        .background(c.cardAlt)
                                        .padding(horizontal = 10.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(Icons.Default.VerifiedUser, null, tint = c.safeGreen, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text(sn, color = c.textHi, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                                    TextButton(
                                        onClick = { vm.unbindRid(sn) },
                                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
                                    ) {
                                        Text("解绑", color = c.warnRed, fontSize = 11.sp)
                                    }
                                }
                            }
                        }
                    }

                    if (candidates.isNotEmpty()) {
                        Text("发现可绑定的设备（云端/蓝牙）", color = c.textMid, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            candidates.take(6).forEach { cand ->
                                Row(
                                    Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(8.dp))
                                        .background(c.cardAlt)
                                        .padding(horizontal = 10.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(Modifier.weight(1f)) {
                                        Text(cand.displayTitle, color = c.textHi, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                                        if (cand.alias.isNotBlank() && cand.alias != cand.sn) {
                                            Text("${cand.sn} · ${cand.areaDesc}", color = c.textLow, fontSize = 10.sp)
                                        } else {
                                            Text(cand.areaDesc, color = c.textLow, fontSize = 10.sp)
                                        }
                                    }
                                    FilledTonalButton(
                                        onClick = { vm.bindRid(cand.sn, cand.alias) },
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 0.dp),
                                        modifier = Modifier.height(30.dp)
                                    ) {
                                        Text("绑定", fontSize = 11.sp)
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showBindDialog = false }) { Text("完成") }
            }
        )
    }

    // 重命名模块备注
    renameTarget?.let { node ->
        var txt by remember { mutableStateOf(node.alias.ifBlank { node.sn }) }
        AlertDialog(
            onDismissRequest = { renameTarget = null },
            title = { Text("修改模块备注") },
            text = {
                OutlinedTextField(value = txt, onValueChange = { txt = it }, singleLine = true)
            },
            confirmButton = {
                TextButton(onClick = { vm.renameReceiver(node.sn, txt); renameTarget = null }) { Text("保存") }
            },
            dismissButton = {
                TextButton(onClick = { renameTarget = null }) { Text("取消") }
            }
        )
    }
}

private fun MainViewModel.stopScanIfNeeded() {
    ble.stopScan()
}

@Composable
private fun ReceiverCard(
    node: ReceiverNode,
    onLocate: () -> Unit,
    onToggleMute: () -> Unit,
    onRename: () -> Unit,
    onDisconnect: (() -> Unit)?,
    onUnbind: (() -> Unit)? = null
) {
    val c = LocalRidColors.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(c.cardAlt)
            .border(1.dp, if (node.online) c.onlineBlue.copy(alpha = 0.4f) else c.border, RoundedCornerShape(14.dp))
            .clickable(onClick = onLocate)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                Icons.Default.Radar,
                null,
                tint = if (node.online) c.onlineBlue else c.offlineGray,
                modifier = Modifier.size(22.dp)
            )
            Spacer(Modifier.width(8.dp))
            Row(
                Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    node.displayTitle,
                    color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.clickable(onClick = onRename)
                )
                if (node.isRemote) {
                    if (node.online) {
                        PillTag("4G", c.safeGreen)
                        SignalBars(node.signal4g, c.safeGreen)
                    } else {
                        PillTag("4G离线", c.offlineGray)
                    }
                } else {
                    PillTag("蓝牙直连", c.brand)
                }
            }
            Text(
                if (!node.online) "离线" else if (node.isRemote) "远程在线" else "本机连接",
                color = if (node.online) c.safeGreen else c.textLow,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold
            )
        }

        // 卫星颗数 · 电压/电量 · 位置
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            val batLabel = when {
                node.batteryPct != null -> "电量 ${node.batteryPct}% (${String.format("%.2f", node.voltage)} V)"
                node.voltage > 0.1 -> "电压 ${String.format("%.2f", node.voltage)} V"
                else -> "电量 --"
            }
            Text(
                "卫星 ${node.satCount} 颗 · $batLabel",
                color = c.textMid, fontSize = 12.sp
            )
            if (!node.isRemote) {
                Text("信号 ${node.bleRssi} dBm", color = c.textLow, fontSize = 11.sp)
            }
        }
        if (node.areaDesc.isNotBlank()) {
            Text(node.areaDesc, color = c.textLow, fontSize = 11.sp)
        }

        // 操作条：静音 / 播报 / 断开
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                onClick = onToggleMute,
                modifier = Modifier.weight(1f).height(32.dp),
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
            ) {
                Icon(
                    if (node.muted) Icons.Default.VolumeOff else Icons.Default.VolumeUp,
                    null,
                    tint = if (node.muted) c.warnRed else c.brand,
                    modifier = Modifier.size(15.dp)
                )
                Spacer(Modifier.width(4.dp))
                Text(if (node.muted) "已静音" else "语音播报", fontSize = 11.sp)
            }
            if (onDisconnect != null) {
                OutlinedButton(
                    onClick = onDisconnect,
                    modifier = Modifier.height(32.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp)
                ) {
                    Text("断开蓝牙", color = c.warnRed, fontSize = 11.sp)
                }
            }
            if (onUnbind != null) {
                OutlinedButton(
                    onClick = onUnbind,
                    modifier = Modifier.height(32.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp)
                ) {
                    Text("解绑", color = c.warnRed, fontSize = 11.sp)
                }
            }
        }
    }
}
