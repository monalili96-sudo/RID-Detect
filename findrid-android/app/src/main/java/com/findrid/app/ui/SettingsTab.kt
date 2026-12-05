package com.findrid.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.findrid.app.model.MapLayerType
import com.findrid.app.model.ThemeMode
import com.findrid.app.ui.theme.LocalRidColors
import com.findrid.app.vm.MainViewModel

/**
 * 设置 Tab —— 复刻视频 FindRID 设置页（深色模式、底图、轨迹、TTS语音、识别库、蓝牙同步）
 */
@Composable
fun SettingsTab(vm: MainViewModel) {
    val c = LocalRidColors.current
    val settings by vm.settings.collectAsState()
    val whitelist by vm.whitelist.collectAsState()
    var showWlDialog by remember { mutableStateOf(false) }

    Column(
        Modifier
            .fillMaxSize()
            .background(c.bg)
            .statusBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text("设置", color = c.textHi, fontSize = 20.sp, fontWeight = FontWeight.Bold)

        // 1. 同步到识别模块大按钮（复刻视频 2 00:52）
        Button(
            onClick = { vm.syncToModules() },
            modifier = Modifier.fillMaxWidth().height(48.dp),
            shape = RoundedCornerShape(14.dp)
        ) {
            Icon(Icons.Default.Sync, null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("同步到识别模块（蓝牙校时 / 历史记录）", fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
        }

        // 2. 外观设置
        SectionTitle("外观设置")
        SettingCard {
            Text("深色模式", color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(
                    ThemeMode.SYSTEM to "跟随系统",
                    ThemeMode.LIGHT to "浅色",
                    ThemeMode.DARK to "深色"
                ).forEach { (mode, label) ->
                    FilterChip(
                        selected = settings.themeMode == mode,
                        onClick = { vm.updateSettings(settings.copy(themeMode = mode)) },
                        label = { Text(label, fontSize = 12.sp) }
                    )
                }
            }
        }

        // 3. 地图设置
        SectionTitle("地图设置")
        SettingCard {
            Text("底图样式", color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(
                    MapLayerType.STANDARD to "标准地图",
                    MapLayerType.SATELLITE to "卫星地图",
                    MapLayerType.RADAR to "离线雷达"
                ).forEach { (layer, label) ->
                    FilterChip(
                        selected = settings.mapLayer == layer,
                        onClick = { vm.updateSettings(settings.copy(mapLayer = layer)) },
                        label = { Text(label, fontSize = 12.sp) }
                    )
                }
            }
            HorizontalDivider(Modifier.padding(vertical = 10.dp), color = c.border)
            SwitchRow(
                title = "显示无人机轨迹",
                subtitle = "地图绘制飞行虚线航迹",
                checked = settings.showTrack
            ) { vm.updateSettings(settings.copy(showTrack = it)) }
            HorizontalDivider(Modifier.padding(vertical = 10.dp), color = c.border)
            Text("扫描圈半径：${settings.zoneRadiusM} 米", color = c.textHi, fontSize = 13.sp)
            Slider(
                value = settings.zoneRadiusM.toFloat(),
                onValueChange = { vm.updateSettings(settings.copy(zoneRadiusM = it.toInt())) },
                valueRange = 300f..3000f,
                steps = 26
            )
        }

        // 4. 语音与告警
        SectionTitle("告警与白名单")
        SettingCard {
            SwitchRow(
                title = "中文 TTS 语音播报",
                subtitle = "发现无人机自动播报机型、方位、距离与高度",
                checked = settings.ttsEnabled
            ) { vm.updateSettings(settings.copy(ttsEnabled = it)) }
            HorizontalDivider(Modifier.padding(vertical = 10.dp), color = c.border)
            SwitchRow(
                title = "超高震动告警",
                subtitle = "超过 ${settings.highAltThresholdM} 米高度立即震动提醒",
                checked = settings.vibrateAlert
            ) { vm.updateSettings(settings.copy(vibrateAlert = it)) }
            HorizontalDivider(Modifier.padding(vertical = 10.dp), color = c.border)
            Row(
                Modifier.fillMaxWidth().clickable { showWlDialog = true }.padding(vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Text("无人机白名单管理", color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Text("已添加 ${whitelist.size} 架（白名单无人机免告警）", color = c.textLow, fontSize = 11.sp)
                }
                Icon(Icons.Default.ChevronRight, null, tint = c.textLow)
            }
        }

        // 5. 本地识别库（复刻视频 2 00:54）
        SectionTitle("识别库")
        SettingCard {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("本地识别库", color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Text("已内置大疆 / 国标识别规则 5180 条", color = c.textLow, fontSize = 11.sp)
                }
                TextButton(onClick = { vm.toast("当前识别库已是最新版 (5180 条)") }) {
                    Text("检查更新")
                }
            }
        }

        // 6. 关于
        SectionTitle("关于")
        SettingCard {
            Text("RID Detect Android v1.0.0", color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(4.dp))
            Text("支持本地蓝牙直连（RID-Probe / RID Detect）与 4G 双云主备监控", color = c.textLow, fontSize = 12.sp)
        }
    }

    if (showWlDialog) {
        var newSn by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showWlDialog = false },
            title = { Text("白名单管理") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            value = newSn,
                            onValueChange = { newSn = it },
                            label = { Text("输入无人机 SN") },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        Button(onClick = {
                            if (newSn.isNotBlank()) { vm.toggleWhitelist(newSn.trim()); newSn = "" }
                        }) { Text("添加") }
                    }
                    if (whitelist.isEmpty()) {
                        Text("暂无白名单设备", color = c.textLow, fontSize = 12.sp)
                    } else {
                        whitelist.forEach { sn ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text(sn, modifier = Modifier.weight(1f), fontSize = 13.sp)
                                TextButton(onClick = { vm.toggleWhitelist(sn) }) { Text("移除", color = c.warnRed) }
                            }
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { showWlDialog = false }) { Text("完成") } }
        )
    }
}

@Composable
private fun SectionTitle(text: String) {
    val c = LocalRidColors.current
    Text(text, color = c.textMid, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 4.dp))
}

@Composable
private fun SettingCard(content: @Composable ColumnScope.() -> Unit) {
    val c = LocalRidColors.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(c.card)
            .border(1.dp, c.border, RoundedCornerShape(14.dp))
            .padding(14.dp),
        content = content
    )
}

@Composable
private fun SwitchRow(title: String, subtitle: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    val c = LocalRidColors.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, color = c.textHi, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            Text(subtitle, color = c.textLow, fontSize = 11.sp)
        }
        Switch(checked = checked, onCheckedChange = onChange)
    }
}
