#pragma once
// clock.h - BLE 校时 + 时间显示
// 手机连上后发 {"cmd":"time","ts":<Unix毫秒>} 校时, 之后设备用 millis 维持时间
// 无 RTC, 重启后需重新校时(小程序每次连接自动发)

#include <stdint.h>

void clockSet(uint64_t unixMs);      // 校时(手机下发 Unix 毫秒时间戳)
bool clockValid();                    // 是否已校时
uint64_t clockNowMs();                // 当前 Unix 毫秒(未校时返回 0)
// 取 "HH:MM" 字符串(北京时区 UTC+8), 未校时返回 "--:--"
void clockHHMM(char* buf, int n);
