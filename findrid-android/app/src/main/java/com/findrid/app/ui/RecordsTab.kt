package com.findrid.app.ui

import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.findrid.app.data.Protocol
import com.findrid.app.model.GeoUtil
import com.findrid.app.model.SortieRecord
import com.findrid.app.ui.theme.LocalRidColors
import com.findrid.app.vm.MainViewModel
import kotlin.math.roundToInt

/**
 * 扫描记录 Tab —— 复刻视频按日期分组折叠展示 + 白名单绿框 + 导出 CSV
 */
@Composable
fun RecordsTab(vm: MainViewModel) {
    val c = LocalRidColors.current
    val ctx = LocalContext.current
    val records by vm.records.collectAsState()
    val whitelist by vm.whitelist.collectAsState()
    val settings by vm.settings.collectAsState()
    val boundRids by vm.boundRids.collectAsState()

    var filter by remember { mutableStateOf(0) } // 0=全部 1=超高 2=白名单
    val expandedDays = remember { mutableStateMapOf<String, Boolean>() }
    var detailRec by remember { mutableStateOf<SortieRecord?>(null) }

    val filtered = remember(records, filter, whitelist, settings.strictBindFilter, boundRids) {
        val bindChecked = if (settings.strictBindFilter) {
            records.filter { it.receiverSn.isBlank() || boundRids.contains(it.receiverSn) }
        } else {
            records
        }
        when (filter) {
            1 -> bindChecked.filter { it.maxAlt > settings.highAltThresholdM }
            2 -> bindChecked.filter { whitelist.contains(it.id) }
            else -> bindChecked
        }
    }

    val grouped = remember(filtered) {
        filtered.groupBy { Protocol.formatDateGroup(it.firstSeen) }
    }

    Column(Modifier.fillMaxSize().background(c.bg).statusBarsPadding()) {
        // 顶部栏
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(Modifier.weight(1f)) {
                Text("扫描记录 (${filtered.size} 条)", color = c.textHi, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                Text("自动记录本地蓝牙与 4G 侦测架次", color = c.textLow, fontSize = 11.sp)
            }
            IconButton(onClick = {
                val csv = vm.repo.exportCsv(filtered, whitelist)
                val send = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_SUBJECT, "FindRID 扫描记录导出")
                    putExtra(Intent.EXTRA_TEXT, csv)
                }
                ctx.startActivity(Intent.createChooser(send, "分享/导出记录"))
            }) {
                Icon(Icons.Default.IosShare, null, tint = c.brand)
            }
            IconButton(onClick = { vm.clearAllRecords() }) {
                Icon(Icons.Default.DeleteOutline, null, tint = c.warnRed)
            }
        }

        // 筛选条
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 2.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            listOf("全部", "超高", "白名单").forEachIndexed { idx, name ->
                FilterChip(
                    selected = filter == idx,
                    onClick = { filter = idx },
                    label = { Text(name, fontSize = 12.sp) }
                )
            }
        }

        if (filtered.isEmpty()) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Default.History, null, tint = c.textLow, modifier = Modifier.size(44.dp))
                    Text("暂无扫描记录", color = c.textMid, fontSize = 14.sp)
                }
            }
        } else {
            LazyColumn(
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                grouped.forEach { (dateLabel, itemsInDay) ->
                    val isExpanded = expandedDays[dateLabel] ?: true
                    item(key = "hdr_$dateLabel") {
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(c.card)
                                .border(1.dp, c.border, RoundedCornerShape(12.dp))
                                .clickable { expandedDays[dateLabel] = !isExpanded }
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(Icons.Default.CalendarMonth, null, tint = c.brand, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Column(Modifier.weight(1f)) {
                                Text(dateLabel, color = c.textHi, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                                Text("共 ${itemsInDay.size} 条架次记录", color = c.textLow, fontSize = 11.sp)
                            }
                            Icon(
                                if (isExpanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                                null, tint = c.textMid
                            )
                        }
                    }
                    if (isExpanded) {
                        items(itemsInDay, key = { it.key }) { r ->
                            val isWl = whitelist.contains(r.id)
                            val isHigh = !isWl && r.maxAlt > settings.highAltThresholdM
                            val borderCol = when {
                                isWl -> c.safeGreen
                                isHigh -> c.warnRed
                                else -> c.border
                            }
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .padding(start = 10.dp)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(c.card)
                                    .border(1.dp, borderCol, RoundedCornerShape(12.dp))
                                    .clickable { detailRec = r }
                                    .padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(
                                    Icons.Default.Flight,
                                    null,
                                    tint = if (isWl) c.safeGreen else if (isHigh) c.warnRed else c.brand,
                                    modifier = Modifier.size(20.dp)
                                )
                                Spacer(Modifier.width(10.dp))
                                Column(Modifier.weight(1f)) {
                                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Text(
                                            r.model,
                                            color = if (isWl) c.safeGreen else c.textHi,
                                            fontSize = 14.sp,
                                            fontWeight = FontWeight.Bold
                                        )
                                        if (isWl) PillTag("白名单", c.safeGreen)
                                        if (isHigh) PillTag("超高", c.warnRed)
                                    }
                                    Text(
                                        "${r.areaDesc.ifBlank { "未知区域" }} · SN: ${r.id}",
                                        color = c.textLow, fontSize = 11.sp
                                    )
                                    Text(
                                        "${Protocol.formatTime(r.firstSeen)} ~ ${Protocol.formatTime(r.lastSeen)} · 最高 ${r.maxAlt.roundToInt()}m · 航程 ${GeoUtil.formatDist(r.distM)}",
                                        color = c.textMid, fontSize = 11.sp
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    detailRec?.let { r ->
        val isWl = whitelist.contains(r.id)
        AlertDialog(
            onDismissRequest = { detailRec = null },
            title = { Text(r.model, fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("序列号：${r.id}")
                    if (r.regNo.isNotBlank()) Text("实名登记号：${r.regNo}")
                    Text("最高高度：${String.format("%.1f", r.maxAlt)} m")
                    Text("累计航程：${GeoUtil.formatDist(r.distM)}")
                    Text("首次发现：${Protocol.formatDateTime(r.firstSeen)}")
                    Text("结束时间：${Protocol.formatDateTime(r.lastSeen)}")
                    Text("来源：${r.src}")
                }
            },
            confirmButton = {
                TextButton(onClick = { vm.toggleWhitelist(r.id); detailRec = null }) {
                    Text(if (isWl) "移出白名单" else "加入白名单", color = if (isWl) c.warnRed else c.safeGreen)
                }
            },
            dismissButton = {
                TextButton(onClick = { vm.deleteRecord(r.key); detailRec = null }) {
                    Text("删除", color = c.warnRed)
                }
            }
        )
    }
}
