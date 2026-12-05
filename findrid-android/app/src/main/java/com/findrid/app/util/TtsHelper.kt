package com.findrid.app.util

import android.content.Context
import android.speech.tts.TextToSpeech
import com.findrid.app.model.GeoUtil
import com.findrid.app.model.RidTarget
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt

/**
 * 中文 TTS 语音播报（复刻视频 2 实拍效果）
 * 示例：“发现无人机 大疆 Air 3S 位于正西方向 水平距离 1.5 千米 高度 38 米”
 */
class TtsHelper(ctx: Context) : TextToSpeech.OnInitListener {
    private var tts: TextToSpeech? = TextToSpeech(ctx.applicationContext, this)
    private var ready = false
    private val lastSpokenAt = ConcurrentHashMap<String, Long>()

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val res = tts?.setLanguage(Locale.SIMPLIFIED_CHINESE)
            ready = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED
            tts?.setSpeechRate(1.05f)
        }
    }

    fun announceTarget(target: RidTarget, refLat: Double, refLon: Double) {
        if (!ready) return
        val now = System.currentTimeMillis()
        val prev = lastSpokenAt[target.key] ?: 0L
        // 同一架飞机每 25 秒最多播报一次，避免刷屏吵闹
        if (now - prev < 25_000L) return
        lastSpokenAt[target.key] = now

        val sb = StringBuilder("发现无人机，${target.displayName}")
        if (target.validPos() && !refLat.isNaN() && !refLon.isNaN()) {
            val dist = GeoUtil.distM(refLat, refLon, target.lat, target.lon)
            val deg = GeoUtil.bearingDeg(refLat, refLon, target.lat, target.lon)
            sb.append("，位于${GeoUtil.bearingText(deg)}，水平距离${GeoUtil.formatDist(dist)}")
        }
        if (target.alt > 0.5) {
            sb.append("，高度${target.alt.roundToInt()}米")
        }
        tts?.speak(sb.toString(), TextToSpeech.QUEUE_ADD, null, "rid_${target.key}_$now")
    }

    fun speak(text: String) {
        if (ready) tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "msg_${System.currentTimeMillis()}")
    }

    fun shutdown() {
        try {
            tts?.stop()
            tts?.shutdown()
        } catch (_: Exception) {
        }
        tts = null
    }
}
