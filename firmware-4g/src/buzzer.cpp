// buzzer.cpp - 蜂鸣器提示音(非阻塞状态机)
// 支持 MH-FMG 高电平触发有源蜂鸣器 (BUZZER_ACTIVE_HIGH=1) 或无源 LEDC PWM (BUZZER_ACTIVE_HIGH=0)
#include "buzzer.h"
#include "config.h"
#include <Arduino.h>

#if BUZZER_ENABLE
static const int BUZZER_CH = 4;   // 避开 UI 背光 LEDC 通道 0

struct Tone { int freq; int ms; };

#if BUZZER_ACTIVE_HIGH
static const Tone s_dingdong[] = { {1200, 140}, {0, 80}, {700, 220} };
static const Tone s_alarm[] = {
  {900, 220}, {0, 140}, {900, 220}, {0, 140}, {900, 220}, {0, 380}
};
static const Tone s_click[] = { {1000, 35} };
#else
// V2 MLT-8530 谐振频点 2700Hz: 在谐振峰附近发声最洪亮省电
static const Tone s_dingdong[] = { {2700, 110}, {0, 60}, {2200, 160} };
static const Tone s_alarm[] = {
  {2700, 180}, {0, 100}, {2700, 180}, {0, 100}, {2700, 180}, {0, 320}
};
static const Tone s_click[] = { {2700, 30} };
#endif

static const Tone* s_seq = nullptr;
static int s_seqLen = 0;
static int s_idx = -1;
static uint32_t s_toneStart = 0;
static bool s_muted = false;

static void applyTone(int freq) {
#if BUZZER_ACTIVE_HIGH
  digitalWrite(BUZZER_PIN, freq > 0 ? HIGH : LOW);
#else
  if (freq <= 0) {
    ledcWrite(BUZZER_CH, 0);
  } else {
    ledcWriteTone(BUZZER_CH, (double)freq);
  }
#endif
}

void buzzerInit() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
#if !BUZZER_ACTIVE_HIGH
  ledcSetup(BUZZER_CH, 2700, 8);
  ledcAttachPin(BUZZER_PIN, BUZZER_CH);
  ledcWrite(BUZZER_CH, 0);
#endif
}

static void playSeq(const Tone* seq, int len) {
  if (s_muted || s_idx >= 0 || len <= 0) return;
  s_seq = seq;
  s_seqLen = len;
  s_idx = 0;
  s_toneStart = millis();
  applyTone(s_seq[0].freq);
}

void buzzerDingDong() {
  playSeq(s_dingdong, (int)(sizeof(s_dingdong) / sizeof(Tone)));
}

void buzzerAlarm() {
  playSeq(s_alarm, (int)(sizeof(s_alarm) / sizeof(Tone)));
}

void buzzerClick() {
  if (s_muted) return;
  s_seq = s_click;
  s_seqLen = 1;
  s_idx = 0;
  s_toneStart = millis();
  applyTone(s_seq[0].freq);
}

void buzzerSetMuted(bool muted) {
  s_muted = muted;
  if (muted) {
    applyTone(0);
    s_idx = -1;
  }
}

bool buzzerIsMuted() { return s_muted; }

bool buzzerBusy() { return s_idx >= 0; }

void buzzerUpdate() {
  if (s_idx < 0) return;
  uint32_t now = millis();
  if (now - s_toneStart < (uint32_t)s_seq[s_idx].ms) return;
  s_idx++;
  if (s_idx >= s_seqLen) {
    applyTone(0);
    s_idx = -1;
    return;
  }
  s_toneStart = now;
  applyTone(s_seq[s_idx].freq);
}

#else
void buzzerInit() {}
void buzzerDingDong() {}
void buzzerAlarm() {}
void buzzerClick() {}
void buzzerSetMuted(bool) {}
bool buzzerIsMuted() { return false; }
void buzzerUpdate() {}
bool buzzerBusy() { return false; }
#endif
