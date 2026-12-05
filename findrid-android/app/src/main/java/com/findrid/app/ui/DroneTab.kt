package com.findrid.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import com.findrid.app.data.Protocol
import com.findrid.app.model.GeoUtil
import com.findrid.app.model.RidTarget
import com.findrid.app.ui.theme.LocalRidColors
import com.findrid.app.vm.MainViewModel
import kotlin.math.roundToInt

/**
 * 无人机主 Tab —— 1:1 复刻视频 FindRID 操作界面
 * - 全屏真实瓦片/雷达地图 + 1km 蓝色虚线扫描圈 + 无人机/飞手/轨迹
 * - 左上 AR 方位罗盘浮窗；右上演示模式开关 + 定位回中
 * - 底部卡片抽屉：机型、地区、距离、高度、SN、实名登记号、无人机/飞手快捷定位按钮
 */
@Composable
fun DroneTab(vm: MainViewModel) {
    val c = LocalRidColors.current
    val targets by vm.targets.collectAsState()
    val receivers by vm.receivers.collectAsState()
    val whitelist by vm.whitelist.collectAsState()
    val settings by vm.settings.collectAsState()
    val myLat by vm.myLat.collectAsState()
    val myLon by vm.myLon.collectAsState()
    val focus by vm.mapFocus.collectAsState()
    val bleState by vm.ble.state.collectAsState()
    val cloudOk by vm.cloud.connected.collectAsState()

    var selectedTarget by remember { mutableStateOf<RidTarget?>(null) }
    var showArOverlay by remember { mutableStateOf(false) }

    Box(Modifier.fillMaxSize()) {
        // 1. 地图层
        FindRidMap(
            centerLat = myLat,
            centerLon = myLon,
            focusTarget = focus,
            layer = settings.mapLayer,
            myLat = myLat,
            myLon = myLon,
            receivers = receivers,
            targets = targets,
            whitelist = whitelist,
            zoneRadiusM = settings.zoneRadiusM,
            showTrack = settings.showTrack,
            modifier = Modifier.fillMaxSize()
        )

        // 2. 顶部栏：左上 AR + 在线来源状态 | 右上 演示模式 + 定位回中
        Row(
            Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                MapFloatButton(text = "AR", active = showArOverlay) { showArOverlay = !showArOverlay }
                // 双模连接状态胶囊（蓝牙直连 / 4G云端）
                Row(
                    Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(c.card.copy(alpha = 0.92f))
                        .border(1.dp, c.border, RoundedCornerShape(12.dp))
                        .padding(horizontal = 10.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    StatusDot(bleState.name == "CONNECTED" || cloudOk)
                    Text(
                        text = when {
                            bleState.name == "CONNECTED" -> "蓝牙已连"
                            cloudOk -> "4G云端"
                            settings.demoMode -> "演示中"
                            else -> "未连模块"
                        },
                        color = c.textHi,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Medium
                    )
                }
            }

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                MapFloatButton(
                    icon = Icons.Default.PlayCircleOutline,
                    text = if (settings.demoMode) "退出演示" else "演示模式",
                    active = settings.demoMode
                ) {
                    vm.toggleDemoMode(!settings.demoMode)
                }
                MapFloatButton(icon = Icons.Default.MyLocation) {
                    vm.focusMap(myLat, myLon)
                }
            }
        }

        // AR 简易方位浮层
        if (showArOverlay) {
            Box(
                Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = 72.dp, start = 16.dp, end = 16.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(Color(0xDD0F172A))
                    .border(1.dp, c.brand, RoundedCornerShape(14.dp))
                    .padding(14.dp)
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("AR 方位辅助视窗", color = Color(0xFF38BDF8), fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    if (targets.isEmpty()) {
                        Text("当前空域暂无目标，可打开右上角「演示模式」预览目标方位指示", color = Color.White, fontSize = 12.sp)
                    } else {
                        targets.take(3).forEach { t ->
                            val dist = if (t.validPos()) GeoUtil.formatDist(GeoUtil.distM(myLat, myLon, t.lat, t.lon)) else "--"
                            val dirStr = if (t.validPos()) GeoUtil.bearingText(GeoUtil.bearingDeg(myLat, myLon, t.lat, t.lon)) else "--"
                            Text("✈ ${t.displayName} · $dirStr · $dist · 高${t.alt.roundToInt()}m", color = Color.White, fontSize = 12.sp)
                        }
                    }
                }
            }
        }

        // 3. 底部抽屉卡片（完全复刻视频 FindRID 目标列表卡片）
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .heightIn(min = 120.dp, max = 310.dp)
                .clip(RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
                .background(c.card)
                .border(1.dp, c.border, RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
        ) {
            Box(
                Modifier
                    .align(Alignment.CenterHorizontally)
                    .padding(top = 8.dp, bottom = 4.dp)
                    .size(38.dp, 4.dp)
                    .clip(CircleShape)
                    .background(c.border)
            )

            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    "无人机（发现 ${targets.size} 架）",
                    color = c.textHi,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Bold
                )
                if (targets.any { it.isHigh && !whitelist.contains(it.id) }) {
                    PillTag("超高告警 ${targets.count { it.isHigh && !whitelist.contains(it.id) }}", c.warnRed)
                }
            }

            if (targets.isEmpty()) {
                Box(
                    Modifier
                        .fillMaxWidth()
                        .padding(vertical = 22.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        "正在侦测附近无人机… 可连接蓝牙模块、4G服务器或开启「演示模式」",
                        color = c.textLow,
                        fontSize = 12.sp
                    )
                }
            } else {
                LazyColumn(
                    contentPadding = PaddingValues(start = 12.dp, end = 12.dp, bottom = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(targets, key = { it.key }) { t ->
                        DroneCard(
                            target = t,
                            myLat = myLat,
                            myLon = myLon,
                            isWhitelist = whitelist.contains(t.id),
                            onLocateDrone = {
                                if (t.validPos()) vm.focusMap(t.lat, t.lon)
                            },
                            onLocatePilot = {
                                if (t.validOpPos()) vm.focusMap(t.opLat, t.opLon)
                                else vm.toast("该目标未广播飞手坐标")
                            },
                            onClick = { selectedTarget = t }
                        )
                    }
                }
            }
        }
    }

    // 4. 详情弹窗
    selectedTarget?.let { t ->
        val isWl = whitelist.contains(t.id)
        AlertDialog(
            onDismissRequest = { selectedTarget = null },
            title = { Text(t.displayName, fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    InfoRow("序列号 (SN)", t.id.ifBlank { "--" })
                    InfoRow("实名登记号", t.regNo.ifBlank { "未广播/待查询" })
                    InfoRow("MAC 地址", t.mac.ifBlank { "--" })
                    InfoRow("高度 / 速度", "${String.format("%.1f", t.alt)} m  ·  ${String.format("%.1f", t.spd)} m/s")
                    InfoRow("航向 / 信号", "${t.dir.roundToInt()}°  ·  ${t.rssi} dBm")
                    InfoRow("信号来源", "${t.src.uppercase()} (${t.receiverSn})")
                    InfoRow("发现时间", Protocol.formatDateTime(t.firstSeen))
                    if (t.validPos()) InfoRow("飞机坐标", String.format("%.6f, %.6f", t.lat, t.lon))
                    if (t.validOpPos()) InfoRow("飞手坐标", String.format("%.6f, %.6f", t.opLat, t.opLon))
                }
            },
            confirmButton = {
                TextButton(onClick = { vm.toggleWhitelist(t.id); selectedTarget = null }) {
                    Text(if (isWl) "移出白名单" else "加入白名单", color = if (isWl) c.warnRed else c.safeGreen)
                }
            },
            dismissButton = {
                TextButton(onClick = { selectedTarget = null }) { Text("关闭") }
            }
        )
    }
}

@Composable
private fun DroneCard(
    target: RidTarget,
    myLat: Double,
    myLon: Double,
    isWhitelist: Boolean,
    onLocateDrone: () -> Unit,
    onLocatePilot: () -> Unit,
    onClick: () -> Unit
) {
    val c = LocalRidColors.current
    val distStr = if (target.validPos()) GeoUtil.formatDist(GeoUtil.distM(myLat, myLon, target.lat, target.lon)) else "--"
    val borderCol = when {
        isWhitelist -> c.safeGreen.copy(alpha = 0.65f)
        target.isHigh -> c.warnRed.copy(alpha = 0.65f)
        else -> c.border
    }

    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(c.cardAlt)
            .border(1.dp, borderCol, RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                Icons.Default.Flight,
                null,
                tint = if (isWhitelist) c.safeGreen else c.brand,
                modifier = Modifier.size(20.dp)
            )
            Spacer(Modifier.width(8.dp))
            Column(Modifier.weight(1f)) {
                Text(target.displayName, color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                Text(
                    target.areaDesc.ifBlank { "未知区域 · ${target.src.uppercase()}" },
                    color = c.textLow,
                    fontSize = 11.sp
                )
            }
            Text(distStr, color = c.brand, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        }

        // 复刻视频 2 的字段展示：序列号 / 实名登记号 / 高度 / 发现时间
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("SN: ${target.id.take(18)}", color = c.textMid, fontSize = 11.sp)
            Text("高 ${String.format("%.1f", target.alt)}m · ${Protocol.formatTime(target.lastSeen)}", color = c.textMid, fontSize = 11.sp)
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                onClick = onLocateDrone,
                modifier = Modifier.weight(1f).height(32.dp),
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
            ) {
                Icon(Icons.Default.LocationOn, null, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(4.dp))
                Text("无人机位置", fontSize = 11.sp)
            }
            OutlinedButton(
                onClick = onLocatePilot,
                modifier = Modifier.weight(1f).height(32.dp),
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp)
            ) {
                Icon(Icons.Default.PersonPinCircle, null, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(4.dp))
                Text("飞手位置", fontSize = 11.sp)
            }
        }
    }
}

@Composable
private fun InfoRow(k: String, v: String) {
    val c = LocalRidColors.current
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(k, color = c.textLow, fontSize = 12.sp)
        Text(v, color = c.textHi, fontSize = 12.sp, fontWeight = FontWeight.Medium)
    }
}
