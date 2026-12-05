// buzzer.cpp - 蜂鸣器提示音(非阻塞状态机)
// 支持 MH-FMG 高电平触发有源蜂鸣器 (BUZZER_ACTIVE_HIGH=1) 或无源 LEDC PWM (BUZZER_ACTIVE_HIGH=0)
#include "buzzer.h"
#include "config.h"
#include <Arduino.h>

#if BUZZER_ENABLE
static const int BUZZER_CH = 8;

struct Tone { int freq; int ms; };

static const Tone s_dingdong[] = { {1200, 140}, {0, 80}, {700, 220} };
static const Tone s_alarm[] = {
  {900, 220}, {0, 140}, {900, 220}, {0, 140}, {900, 220}, {0, 380}
};

static const Tone* s_seq = nullptr;
static int s_seqLen = 0;
static int s_idx = -1;
static uint32_t s_toneStart = 0;

static void applyTone(int freq) {
#if BUZZER_ACTIVE_HIGH
  digitalWrite(BUZZER_PIN, freq > 0 ? HIGH : LOW);
#else
  if (freq <= 0) {
    ledcWrite(BUZZER_CH, 0);
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    ledcChangeFrequency(BUZZER_CH, (uint32_t)freq, 8);
    ledcWrite(BUZZER_CH, 128);
  }
#endif
}

void buzzerInit() {
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
#if !BUZZER_ACTIVE_HIGH
  ledcSetup(BUZZER_CH, 1000, 8);
  ledcAttachPin(BUZZER_PIN, BUZZER_CH);
  ledcWrite(BUZZER_CH, 0);
#endif
}

static void playSeq(const Tone* seq, int len) {
  if (s_idx >= 0 || len <= 0) return;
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
void buzzerUpdate() {}
bool buzzerBusy() { return false; }
#endif
