// buzzer.cpp - 蜂鸣器提示音(非阻塞状态机)
// 触发源: scanner emitTarget —— 新目标叮咚 / 超高告警音
// 硬件: 无源蜂鸣器接 BUZZER_PIN → 用 LEDC PWM 输出方波(有源蜂鸣器也兼容)
#include "buzzer.h"
#include "config.h"
#include <Arduino.h>

#if BUZZER_ENABLE
static const int BUZZER_CH = 8;   // LEDC 通道(与背光通道 0 不冲突)

// 音序: {freqHz, 时长ms}, freq=0 表示静音间隔
struct Tone { int freq; int ms; };

// 叮咚: 叮(高音短) → 停 → 咚(低音长)
static const Tone s_dingdong[] = { {1200, 150}, {0, 90}, {700, 260} };
// 告警: 急促三连(响 250ms 停 150ms ×3)
static const Tone s_alarm[] = {
  {900, 250}, {0, 150}, {900, 250}, {0, 150}, {900, 250}, {0, 400}
};

static const Tone* s_seq = nullptr;
static int s_seqLen = 0;
static int s_idx = -1;          // 当前音下标(-1=空闲)
static uint32_t s_toneStart = 0; // 当前音开始时间

void buzzerInit() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  ledcSetup(BUZZER_CH, 1000, 8);
  ledcAttachPin(BUZZER_PIN, BUZZER_CH);
}

// 启动一段音序(若正在播放则忽略, 避免打断当前提示)
static void playSeq(const Tone* seq, int len) {
  if (s_idx >= 0) return;        // 正在播放 → 忽略新触发
  s_seq = seq;
  s_seqLen = len;
  s_idx = 0;
  s_toneStart = millis();
}

void buzzerDingDong() {
  if (s_idx >= 0) return;
  playSeq(s_dingdong, (int)(sizeof(s_dingdong) / sizeof(Tone)));
}

void buzzerAlarm() {
  playSeq(s_alarm, (int)(sizeof(s_alarm) / sizeof(Tone)));
}

bool buzzerBusy() { return s_idx >= 0; }

void buzzerUpdate() {
  if (s_idx < 0) return;
  uint32_t now = millis();
  if (now - s_toneStart < (uint32_t)s_seq[s_idx].ms) return;
  // 当前音播完 → 下一个
  s_idx++;
  if (s_idx >= s_seqLen) {
    // 全部播完 → 停止输出
    ledcWrite(BUZZER_CH, 0);
    digitalWrite(BUZZER_PIN, LOW);
    s_idx = -1;
    return;
  }
  s_toneStart = now;
  int freq = s_seq[s_idx].freq;
  if (freq <= 0) {
    ledcWrite(BUZZER_CH, 0);            // 静音间隔
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    ledcChangeFrequency(BUZZER_CH, (uint32_t)freq, 8);
    ledcWrite(BUZZER_CH, 128);          // 50% 占空比(响)
  }
}

#else   // BUZZER_ENABLE == 0
void buzzerInit() {}
void buzzerDingDong() {}
void buzzerAlarm() {}
void buzzerUpdate() {}
bool buzzerBusy() { return false; }
#endif
