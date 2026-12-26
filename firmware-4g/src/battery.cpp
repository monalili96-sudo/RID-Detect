// battery.cpp - 电池电量检测 (V1: GPIO4 ADC1_CH3 | V2: GPIO1 ADC1_CH0, 均为 1/2 分压 -> ×2 还原)
// 判断: >4300mV = 充电拉高/未接电池(不可靠)
#include "battery.h"
#include "config.h"
#include <Arduino.h>
#include <esp_adc_cal.h>

#define PIN_BAT_VOLT BAT_ADC_PIN

static esp_adc_cal_characteristics_t s_adcChars;

void batteryInit() {
  // ADC1 (V1=GPIO4 / V2=GPIO1), 12dB 衰减(0-3.3V 量程), 12bit, 出厂校准 1100mV 参考
  esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_12, ADC_WIDTH_BIT_12, 1100, &s_adcChars);
}

uint32_t batteryVoltageMv() {
  // 多采样中值滤波(8 次, 去头尾 2 个取中间 4 个均值):
  // ESP32-S3 ADC 有噪声, 且 WiFi/BLE 每 4s 轮换时射频电流变化会拉低/回升电池电压,
  // 单次采样会导致电量显示"一会多一会少"上下跳. 中值滤波消除尖峰 + 稳定读数
  const int N = 8;
  uint32_t samples[N];
  for (int i = 0; i < N; i++) {
    samples[i] = esp_adc_cal_raw_to_voltage(analogRead(PIN_BAT_VOLT), &s_adcChars);
    delay(2);   // 等 ADC 稳定
  }
  // 冒泡排序(小数组够用)
  for (int i = 0; i < N - 1; i++)
    for (int j = 0; j < N - 1 - i; j++)
      if (samples[j] > samples[j + 1]) { uint32_t t = samples[j]; samples[j] = samples[j + 1]; samples[j + 1] = t; }
  uint32_t sum = 0;
  for (int i = 2; i < 6; i++) sum += samples[i];   // 去最大/最小各 2 个(抗尖峰)
  // 官方: 分压 1/2, 校准值 ×2 还原真实电池电压
  return (sum / 4) * 2;
}

int batteryPercent(uint32_t vMv) {
  if (vMv > 4300) return -1;              // 充电中/未接电池
  int pct = ((int)vMv - 3400) * 100 / 800;    // 4.2V=100% ~ 3.4V=0% (先转有符号防 <3.4V 下溢)
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  return pct;
}
