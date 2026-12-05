#pragma once
// 电池电压检测 (LILYGO T-Display S3: GPIO4 ADC, 分压 1/2, 官方示例公式)
#include <stdint.h>

void batteryInit();
// 电池电压 mV (已 ×2 还原分压). USB 充电/未接电池时 >4300mV
uint32_t batteryVoltageMv();
// 电量: -1=充电中(USB), 0-100=电池电量百分比 (4.2V=100%, 3.4V=0%)
int batteryPercent(uint32_t vMv);
