package com.findrid.app.ui

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.sp
import com.findrid.app.model.*
import com.findrid.app.ui.theme.LocalRidColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit
import kotlin.math.*

/** 瓦片内存缓存 + 异步下载器 */
object TileCache {
    private val cache = object : LruCache<String, ImageBitmap>(180) {}
    private val pending = mutableSetOf<String>()
    private val http = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(6, TimeUnit.SECONDS)
        .build()

    fun get(key: String): ImageBitmap? = cache.get(key)

    suspend fun load(
        layer: MapLayerType,
        z: Int,
        x: Int,
        y: Int
    ): ImageBitmap? {
        if (layer == MapLayerType.RADAR) return null
        val key = "${layer.name}_${z}_${x}_${y}"
        cache.get(key)?.let { return it }
        synchronized(pending) {
            if (pending.contains(key)) return null
            pending.add(key)
        }
        return try {
            withContext(Dispatchers.IO) {
                val url = when (layer) {
                    MapLayerType.STANDARD ->
                        "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x=$x&y=$y&z=$z"
                    MapLayerType.SATELLITE ->
                        "https://webst01.is.autonavi.com/appmaptile?style=6&x=$x&y=$y&z=$z"
                    MapLayerType.RADAR -> ""
                }
                val req = Request.Builder()
                    .url(url)
                    .header("User-Agent", "Mozilla/5.0 RIDDetect-Android/1.0")
                    .build()
                http.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) return@withContext null
                    val bytes = resp.body?.bytes() ?: return@withContext null
                    val bmp: Bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                        ?: return@withContext null
                    val img = bmp.asImageBitmap()
                    cache.put(key, img)
                    img
                }
            }
        } catch (_: Exception) {
            null
        } finally {
            synchronized(pending) { pending.remove(key) }
        }
    }
}

/**
 * FindRID 原生高性能瓦片 + 矢量雷达地图
 * - 有网时自动加载高德标准/卫星底图（GCJ-02 精准对齐，免 Key）
 * - 无网或纯雷达模式下优雅退化为雷达网格，本地蓝牙工作绝不白屏
 */
@Composable
fun FindRidMap(
    centerLat: Double,
    centerLon: Double,
    focusTarget: LatLng?,
    layer: MapLayerType,
    myLat: Double,
    myLon: Double,
    receivers: List<ReceiverNode>,
    targets: List<RidTarget>,
    whitelist: Set<String>,
    zoneRadiusM: Int,
    showTrack: Boolean,
    modifier: Modifier = Modifier
) {
    val c = LocalRidColors.current
    val textMeasurer = rememberTextMeasurer()
    val scope = rememberCoroutineScope()

    // 视图中心（GCJ-02）与缩放级
    var zoom by remember { mutableStateOf(14.5f) }
    var viewLat by remember { mutableStateOf(GeoUtil.wgs84ToGcj02(centerLat, centerLon).lat) }
    var viewLon by remember { mutableStateOf(GeoUtil.wgs84ToGcj02(centerLat, centerLon).lon) }
    var tileTrigger by remember { mutableStateOf(0) }

    LaunchedEffect(focusTarget) {
        if (focusTarget != null) {
            val g = GeoUtil.wgs84ToGcj02(focusTarget.lat, focusTarget.lon)
            viewLat = g.lat
            viewLon = g.lon
            if (zoom < 14.5f) zoom = 15.0f
        }
    }

    Box(
        modifier
            .fillMaxSize()
            .background(if (c.isDark) Color(0xFF0E1726) else Color(0xFFE9EFF5))
            .pointerInput(Unit) {
                detectTransformGestures { _, pan, gestureZoom, _ ->
                    if (gestureZoom != 1f) {
                        zoom = (zoom + ln(gestureZoom) / ln(2f)).coerceIn(10f, 18f)
                    }
                    // 把像素平移转换成经纬度偏移
                    val scalePx = 256.0 * 2.0.pow(zoom.toDouble())
                    val dLon = -(pan.x / scalePx) * 360.0
                    val latRad = Math.toRadians(viewLat)
                    val dLat = (pan.y / scalePx) * 360.0 * cos(latRad)
                    viewLat = (viewLat + dLat).coerceIn(-85.0, 85.0)
                    viewLon = (viewLon + dLon).coerceIn(-180.0, 180.0)
                }
            }
    ) {
        Canvas(Modifier.fillMaxSize()) {
            val _tick = tileTrigger // 触发重绘订阅
            val zInt = zoom.roundToInt().coerceIn(10, 18)
            val scaleFactor = 2.0.pow((zoom - zInt).toDouble()).toFloat()
            val tileSizePx = 256f * scaleFactor

            val cxWorld = lonToWorldX(viewLon, zInt)
            val cyWorld = latToWorldY(viewLat, zInt)

            fun gcjToScreen(lat: Double, lon: Double): Offset {
                val wx = lonToWorldX(lon, zInt)
                val wy = latToWorldY(lat, zInt)
                return Offset(
                    size.width / 2f + ((wx - cxWorld) * tileSizePx).toFloat(),
                    size.height / 2f + ((wy - cyWorld) * tileSizePx).toFloat()
                )
            }

            // 1. 绘制瓦片底图或网格
            if (layer != MapLayerType.RADAR) {
                val n = 1 shl zInt
                val minTx = floor(cxWorld - size.width / (2f * tileSizePx)).toInt()
                val maxTx = floor(cxWorld + size.width / (2f * tileSizePx)).toInt()
                val minTy = floor(cyWorld - size.height / (2f * tileSizePx)).toInt()
                val maxTy = floor(cyWorld + size.height / (2f * tileSizePx)).toInt()

                for (tx in minTx..maxTx) {
                    for (ty in minTy..maxTy) {
                        if (ty < 0 || ty >= n) continue
                        val wrapX = ((tx % n) + n) % n
                        val left = size.width / 2f + ((tx - cxWorld) * tileSizePx).toFloat()
                        val top = size.height / 2f + ((ty - cyWorld) * tileSizePx).toFloat()
                        val key = "${layer.name}_${zInt}_${wrapX}_${ty}"
                        val img = TileCache.get(key)
                        if (img != null) {
                            drawImage(
                                image = img,
                                dstOffset = androidx.compose.ui.unit.IntOffset(left.roundToInt(), top.roundToInt()),
                                dstSize = androidx.compose.ui.unit.IntSize(ceil(tileSizePx).toInt() + 1, ceil(tileSizePx).toInt() + 1)
                            )
                        } else {
                            // 网格占位底色 + 异步加载瓦片
                            drawRect(
                                color = if (c.isDark) Color(0xFF131D2D) else Color(0xFFE5ECF3),
                                topLeft = Offset(left, top),
                                size = Size(tileSizePx, tileSizePx)
                            )
                            drawRect(
                                color = if (c.isDark) Color(0xFF1D2C42) else Color(0xFFD4DEE9),
                                topLeft = Offset(left, top),
                                size = Size(tileSizePx, tileSizePx),
                                style = Stroke(1f)
                            )
                            scope.launch {
                                val loaded = TileCache.load(layer, zInt, wrapX, ty)
                                if (loaded != null) tileTrigger++
                            }
                        }
                    }
                }
            } else {
                // 纯雷达网格模式
                val step = 64f
                var gx = (size.width / 2f) % step
                while (gx < size.width) {
                    drawLine(c.border.copy(alpha = 0.5f), Offset(gx, 0f), Offset(gx, size.height), 1f)
                    gx += step
                }
                var gy = (size.height / 2f) % step
                while (gy < size.height) {
                    drawLine(c.border.copy(alpha = 0.5f), Offset(0f, gy), Offset(size.width, gy), 1f)
                    gy += step
                }
            }

            // 计算当前缩放比例下 1 米对应的像素数
            val metersPerPixel = (156543.03392 * cos(Math.toRadians(viewLat)) / 2.0.pow(zoom.toDouble())).toFloat()
            val pxPerMeter = 1f / metersPerPixel.coerceAtLeast(0.01f)

            // 2. 绘制所有识别模块节点与虚线扫描圈（在线蓝圈，离线灰圈）
            val dashEffect = PathEffect.dashPathEffect(floatArrayOf(14f, 10f), 0f)
            receivers.forEach { rx ->
                if (!rx.validPos()) return@forEach
                val g = GeoUtil.wgs84ToGcj02(rx.lat, rx.lon)
                val pos = gcjToScreen(g.lat, g.lon)
                val col = if (rx.online) c.onlineBlue else c.offlineGray
                val rPx = (zoneRadiusM * pxPerMeter).coerceAtLeast(24f)

                drawCircle(col.copy(alpha = 0.08f), radius = rPx, center = pos)
                drawCircle(col.copy(alpha = 0.85f), radius = rPx, center = pos, style = Stroke(3.2f, pathEffect = dashEffect))

                // 雷达基站圆标
                drawCircle(Color.White, radius = 15f, center = pos)
                drawCircle(col, radius = 12f, center = pos)
                drawCircle(Color.White, radius = 4f, center = pos)
                drawLabel(textMeasurer, rx.displayTitle, pos + Offset(0f, 22f), col, c.card)
            }

            // 3. 本机手机蓝点
            val myGcj = GeoUtil.wgs84ToGcj02(myLat, myLon)
            val myPt = gcjToScreen(myGcj.lat, myGcj.lon)
            drawCircle(c.brand.copy(alpha = 0.18f), radius = 24f, center = myPt)
            drawCircle(Color.White, radius = 11f, center = myPt)
            drawCircle(c.brand, radius = 8f, center = myPt)

            // 4. 绘制无人机目标 + 轨迹 + 遥控器飞手位置与连线
            targets.forEach { t ->
                if (!t.validPos()) return@forEach
                val isWl = whitelist.contains(t.id)
                val droneCol = when {
                    isWl -> c.safeGreen
                    t.isHigh -> c.warnRed
                    else -> Color(0xFFEF4444)
                }

                // 轨迹线
                if (showTrack && t.history.size > 1) {
                    val path = Path()
                    t.history.forEachIndexed { idx, pt ->
                        val pg = GeoUtil.wgs84ToGcj02(pt.lat, pt.lon)
                        val sp = gcjToScreen(pg.lat, pg.lon)
                        if (idx == 0) path.moveTo(sp.x, sp.y) else path.lineTo(sp.x, sp.y)
                    }
                    drawPath(path, color = c.onlineBlue.copy(alpha = 0.8f), style = Stroke(4.5f, pathEffect = dashEffect))
                }

                val dg = GeoUtil.wgs84ToGcj02(t.lat, t.lon)
                val dPt = gcjToScreen(dg.lat, dg.lon)

                // 飞手位置 + 虚线连接无人机
                if (t.validOpPos()) {
                    val og = GeoUtil.wgs84ToGcj02(t.opLat, t.opLon)
                    val oPt = gcjToScreen(og.lat, og.lon)
                    drawLine(
                        color = Color(0xFF8B5CF6).copy(alpha = 0.8f),
                        start = dPt,
                        end = oPt,
                        strokeWidth = 3.5f,
                        pathEffect = dashEffect
                    )
                    // 飞手遥控器方标
                    drawCircle(Color.White, radius = 13f, center = oPt)
                    drawCircle(Color(0xFF6366F1), radius = 10f, center = oPt)
                    drawLabel(textMeasurer, "飞手", oPt + Offset(0f, 18f), Color(0xFF6366F1), c.card)
                }

                // 旋转无人机图标
                drawDroneIcon(dPt, t.dir.toFloat(), droneCol)
                drawLabel(textMeasurer, t.displayName, dPt + Offset(0f, -26f), droneCol, c.card)
            }
        }
    }
}

private fun DrawScope.drawDroneIcon(center: Offset, headingDeg: Float, color: Color) {
    drawCircle(color.copy(alpha = 0.22f), radius = 24f, center = center)
    rotate(degrees = headingDeg, pivot = center) {
        val arm = 13f
        drawLine(Color.White, center + Offset(-arm, -arm), center + Offset(arm, arm), strokeWidth = 6f, cap = StrokeCap.Round)
        drawLine(Color.White, center + Offset(arm, -arm), center + Offset(-arm, arm), strokeWidth = 6f, cap = StrokeCap.Round)
        drawLine(color, center + Offset(-arm, -arm), center + Offset(arm, arm), strokeWidth = 3.5f, cap = StrokeCap.Round)
        drawLine(color, center + Offset(arm, -arm), center + Offset(-arm, arm), strokeWidth = 3.5f, cap = StrokeCap.Round)
        listOf(
            Offset(-arm, -arm), Offset(arm, -arm),
            Offset(-arm, arm), Offset(arm, arm)
        ).forEach { p ->
            drawCircle(color, radius = 5f, center = center + p, style = Stroke(2f))
        }
        // 机头箭头
        val head = Path().apply {
            moveTo(center.x, center.y - 12f)
            lineTo(center.x - 6f, center.y + 4f)
            lineTo(center.x + 6f, center.y + 4f)
            close()
        }
        drawPath(head, color = Color.White)
        drawPath(head, color = color, style = Stroke(2f))
    }
}

private fun DrawScope.drawLabel(
    tm: TextMeasurer,
    text: String,
    centerBottom: Offset,
    fg: Color,
    bg: Color
) {
    val res = tm.measure(
        text = text,
        style = TextStyle(fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = fg)
    )
    val pw = res.size.width + 14f
    val ph = res.size.height + 6f
    val tl = Offset(centerBottom.x - pw / 2f, centerBottom.y - ph / 2f)
    drawRoundRect(bg.copy(alpha = 0.92f), topLeft = tl, size = Size(pw, ph), cornerRadius = CornerRadius(10f, 10f))
    drawRoundRect(fg.copy(alpha = 0.45f), topLeft = tl, size = Size(pw, ph), cornerRadius = CornerRadius(10f, 10f), style = Stroke(1.5f))
    drawText(res, topLeft = Offset(tl.x + 7f, tl.y + 3f))
}

private fun lonToWorldX(lon: Double, z: Int): Double = ((lon + 180.0) / 360.0) * (1 shl z)
private fun latToWorldY(lat: Double, z: Int): Double {
    val rad = Math.toRadians(lat)
    return (1.0 - ln(tan(rad) + 1.0 / cos(rad)) / PI) / 2.0 * (1 shl z)
}
