package com.findrid.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.findrid.app.ui.theme.LocalRidColors

@Composable
fun StatusDot(active: Boolean, sizeDp: Int = 8) {
    val c = LocalRidColors.current
    Box(
        Modifier
            .size(sizeDp.dp)
            .clip(CircleShape)
            .background(if (active) c.safeGreen else c.offlineGray)
    )
}

@Composable
fun PillTag(text: String, color: Color) {
    Box(
        Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(color.copy(alpha = 0.14f))
            .border(1.dp, color.copy(alpha = 0.45f), RoundedCornerShape(6.dp))
            .padding(horizontal = 6.dp, vertical = 2.dp)
    ) {
        Text(text, color = color, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
    }
}

/** 优化版 4G 信号格绘制 */
@Composable
fun SignalBars(level: Int, activeColor: Color) {
    val c = LocalRidColors.current
    Canvas(Modifier.size(16.dp, 12.dp)) {
        val bw = size.width / 5.5f
        val gap = bw * 0.4f
        for (i in 0 until 4) {
            val h = size.height * (0.3f + 0.23f * i)
            val x = i * (bw + gap)
            val y = size.height - h
            drawRoundRect(
                color = if (i < level) activeColor else c.border,
                topLeft = Offset(x, y),
                size = Size(bw, h),
                cornerRadius = CornerRadius(2f, 2f)
            )
        }
    }
}

@Composable
fun MapFloatButton(
    icon: ImageVector? = null,
    text: String? = null,
    active: Boolean = false,
    onClick: () -> Unit
) {
    val c = LocalRidColors.current
    Box(
        Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(if (active) c.brand else c.card.copy(alpha = 0.94f))
            .border(1.dp, if (active) c.brand else c.border, RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = if (text != null) 10.dp else 9.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            if (icon != null) {
                Icon(icon, null, tint = if (active) Color.White else c.textHi, modifier = Modifier.size(18.dp))
            }
            if (text != null) {
                Text(
                    text,
                    color = if (active) Color.White else c.textHi,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
    }
}
