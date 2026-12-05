package com.findrid.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import com.findrid.app.model.ThemeMode

data class FindRidColors(
    val isDark: Boolean,
    val bg: Color,
    val card: Color,
    val cardAlt: Color,
    val border: Color,
    val textHi: Color,
    val textMid: Color,
    val textLow: Color,
    val brand: Color,
    val brandSoft: Color,
    val onlineBlue: Color,
    val offlineGray: Color,
    val safeGreen: Color,
    val warnRed: Color,
    val amber: Color
)

private val LightColors = FindRidColors(
    isDark = false,
    bg = Color(0xFFF3F6FA),
    card = Color(0xFFFFFFFF),
    cardAlt = Color(0xFFF8FAFC),
    border = Color(0xFFE2E8F0),
    textHi = Color(0xFF0F172A),
    textMid = Color(0xFF475569),
    textLow = Color(0xFF94A3B8),
    brand = Color(0xFF2563EB),
    brandSoft = Color(0xFFEFF6FF),
    onlineBlue = Color(0xFF2563EB),
    offlineGray = Color(0xFF94A3B8),
    safeGreen = Color(0xFF10B981),
    warnRed = Color(0xFFEF4444),
    amber = Color(0xFFF59E0B)
)

private val DarkColors = FindRidColors(
    isDark = true,
    bg = Color(0xFF0B111B),
    card = Color(0xFF141D2B),
    cardAlt = Color(0xFF1B2638),
    border = Color(0xFF263348),
    textHi = Color(0xFFF1F5F9),
    textMid = Color(0xFF94A3B8),
    textLow = Color(0xFF64748B),
    brand = Color(0xFF3B82F6),
    brandSoft = Color(0xFF1E3A5F),
    onlineBlue = Color(0xFF38BDF8),
    offlineGray = Color(0xFF64748B),
    safeGreen = Color(0xFF34D399),
    warnRed = Color(0xFFF87171),
    amber = Color(0xFFFBBF24)
)

val LocalRidColors = staticCompositionLocalOf { LightColors }

@Composable
fun FindRidTheme(mode: ThemeMode, content: @Composable () -> Unit) {
    val dark = when (mode) {
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
    }
    val ridColors = if (dark) DarkColors else LightColors
    val scheme = if (dark) {
        darkColorScheme(
            primary = ridColors.brand,
            background = ridColors.bg,
            surface = ridColors.card,
            onBackground = ridColors.textHi,
            onSurface = ridColors.textHi
        )
    } else {
        lightColorScheme(
            primary = ridColors.brand,
            background = ridColors.bg,
            surface = ridColors.card,
            onBackground = ridColors.textHi,
            onSurface = ridColors.textHi
        )
    }
    CompositionLocalProvider(LocalRidColors provides ridColors) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
