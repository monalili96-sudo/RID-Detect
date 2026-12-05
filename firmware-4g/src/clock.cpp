// clock.cpp - BLE 校时实现
#include "clock.h"
#include <Arduino.h>
#include <stdio.h>

static uint64_t s_base = 0;   // 校时时刻的 Unix 毫秒 - millis()
static bool s_valid = false;

void clockSet(uint64_t unixMs) {
  s_base = unixMs - millis();
  s_valid = true;
}

bool clockValid() { return s_valid; }

uint64_t clockNowMs() {
  if (!s_valid) return 0;
  return s_base + millis();
}

void clockHHMM(char* buf, int n) {
  if (!s_valid) { snprintf(buf, n, "--:--"); return; }
  uint64_t sec = clockNowMs() / 1000;
  sec += 8 * 3600;   // 北京时间 UTC+8
  uint32_t h = (sec / 3600) % 24;
  uint32_t m = (sec / 60) % 60;
  snprintf(buf, n, "%02lu:%02lu", (unsigned long)h, (unsigned long)m);
}
