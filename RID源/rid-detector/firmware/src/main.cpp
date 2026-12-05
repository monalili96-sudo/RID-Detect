// RID 随身侦测验证机 - 主程序
// 相位调度: BLE 扫描相位 ↔ WiFi 抓包相位 分时轮换
// 数据出口: USB 串口(115200) 与 BLE UART(手机小程序)

#include <Arduino.h>
#include "config.h"
#include "scanner.h"
#include "ble_uart.h"
#include "rid_targets.h"
#include "esp_wifi.h"
#include "ui.h"
#include "clock.h"
#include "battery.h"
#include "storage.h"
#include "device_sn.h"
#include <driver/gpio.h>   // gpio_hold_dis(深睡唤醒后释放 GPIO0 hold)

enum Phase { PHASE_BLE, PHASE_WIFI };
static Phase s_phase = PHASE_BLE;
static uint32_t s_phaseStart = 0;

static void onBleCmd(const char* json) {
  Serial.printf("[cmd] %s\n", json);

  // BLE 校时: {"cmd":"time","ts":<Unix毫秒>}
  if (strstr(json, "\"time\"") && strstr(json, "\"ts\"")) {
    const char* p = strstr(json, "\"ts\"");
    if (p) {
      unsigned long long ts = strtoull(p + 5, nullptr, 10);
      if (ts > 1600000000000ULL) {   // 合法性: 2020 年之后
        clockSet(ts);
        Serial.println("[clock] 已校时");
        char ok[64];
        char hhmm[8];
        clockHHMM(hhmm, sizeof(hhmm));
        snprintf(ok, sizeof(ok), "{\"t\":\"clock\",\"ok\":true,\"time\":\"%s\"}", hhmm);
        bleUartSend(ok);
        return;
      }
    }
  }

  // 历史下发: {"cmd":"hist"} 回传最近 N 条架次记录(逐条 BLE 发送, 最新在前)
  if (strstr(json, "\"hist\"")) {
    storageHistReset();
    char line[320];
    int remain = 0;
    int sent = 0;
    while (sent < STORAGE_HIST_MAX && storageHistNext(line, sizeof(line), &remain) > 0) {
      bleUartSend(line);
      sent++;
      if (remain <= 0) break;
    }
    Serial.printf("[storage] hist 下发 %d 条\n", sent);
    return;
  }

  // 设备序列号: {"cmd":"setsn","sn":"CY2608010001"} 写入 NVS(断电不丢)
  if (strstr(json, "\"setsn\"") && strstr(json, "\"sn\"")) {
    const char* p = strstr(json, "\"sn\"");
    p = strchr(p + 4, '"');          // 找到 sn 值起点
    if (p) {
      p++;
      char sn[SN_LEN + 1];
      int i = 0;
      while (*p && *p != '"' && i < SN_LEN) sn[i++] = *p++;
      sn[i] = 0;
      if (snSet(sn)) {
        // 回显真实 SN(避免拼接错)
        char ok[48];
        char cur[SN_LEN + 1];
        snGet(cur, sizeof(cur));
        snprintf(ok, sizeof(ok), "{\"t\":\"sn\",\"ok\":true,\"sn\":\"%s\"}", cur);
        bleUartSend(ok);
      } else {
        bleUartSend("{\"t\":\"sn\",\"ok\":false}");
      }
    }
    return;
  }

  // 读取设备序列号: {"cmd":"sn"} 回显 {"t":"sn","ok":true,"sn":"..."}
  // (小程序"我的"页显示真实 SN; 之前只显示广播名 RID-Probe)
  if (strstr(json, "\"cmd\":\"sn\"") && !strstr(json, "setsn")) {
    char cur[SN_LEN + 1];
    snGet(cur, sizeof(cur));
    char ok[48];
    snprintf(ok, sizeof(ok), "{\"t\":\"sn\",\"ok\":true,\"sn\":\"%s\"}", cur);
    bleUartSend(ok);
    return;
  }

  // 清空历史记录: {"cmd":"histclear"} 清固件 LittleFS 全部架次记录(记录页"清空"联动)
  if (strstr(json, "\"histclear\"")) {
    storageClear();
    bleUartSend("{\"t\":\"histclear\",\"ok\":true}");
    return;
  }

  // 简单命令: {"cmd":"status"} 上报状态
  char buf[160];
  int n = RidTargets::statusJson(buf, sizeof(buf), s_phase == PHASE_BLE ? 0 : 1,
                                 scannerGetChannel(), 0);
  if (n > 0) {
    buf[n] = 0;
    bleUartSend(buf);
  }
}

void switchPhase(Phase p) {
  s_phase = p;
  s_phaseStart = millis();
  if (p == PHASE_BLE) {
#if RID_WIFI_ENABLE
    esp_wifi_set_promiscuous(false);   // 释放射频给 BLE
#endif
    scannerStartBle();
  } else {
    scannerStopBle();
#if RID_WIFI_ENABLE
    esp_wifi_set_promiscuous(true);    // 恢复 WiFi 抓包
#endif
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== RID 侦测验证机 ===");

  bleUartInit();
  bleUartSetCmdHandler(onBleCmd);

  storageInit();   // LittleFS 挂载 + 载入历史记录
  snInit();        // 设备序列号 NVS 加载(打印当前 SN)

  uiInit();   // 屏幕 + 触控
  // 深睡唤醒后必须释放 GPIO0 的 hold(否则 BOOT 键保持锁定状态, 翻页/唤醒会失灵)
  gpio_hold_dis(GPIO_NUM_0);
  batteryInit();   // 电池电压 ADC

#if RID_WIFI_ENABLE
  scannerInit();
#endif

  switchPhase(PHASE_BLE);
}

void loop() {
  uint32_t now = millis();

  // 相位切换 + WiFi 跳频 (暂停侦测时冻结)
  if (!scannerPaused()) {
    if (s_phase == PHASE_BLE && now - s_phaseStart >= BLE_PHASE_MS) {
      switchPhase(PHASE_WIFI);
    } else if (s_phase == PHASE_WIFI && now - s_phaseStart >= WIFI_PHASE_MS) {
      switchPhase(PHASE_BLE);
    }

    // WiFi 相位内信道跳频
    if (s_phase == PHASE_WIFI) {
#if RID_WIFI_ENABLE
      scannerWifiPhaseTick();
#endif
    }
  }

  // 周期清理过期目标(10 秒)
  static uint32_t lastPrune = 0;
  if (now - lastPrune >= 2000) {
    lastPrune = now;
    scannerPrune(now / 1000);
  }

  bleUartPoll();   // 处理 BLE 接收的命令(必须在 loop 上下文, 不能在 onWrite 回调里)

  scannerFlushTx();  // 把回调里入队的目标 JSON 在 loop 上下文统一输出, 防串口切碎

  // 周期落盘侦测记录(15s)
  static uint32_t lastStore = 0;
  if (now - lastStore >= STORAGE_FLUSH_MS) {
    lastStore = now;
    storageFlush();
  }

  // USB 串口校时支持(批量刷机流水线用): 串口收到 {"cmd":"time","ts":...} 也校时
  while (Serial.available()) {
    static char s_serBuf[160];
    static uint8_t s_serLen = 0;
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (s_serLen > 0) {
        s_serBuf[s_serLen] = 0;
        onBleCmd(s_serBuf);   // 复用命令处理(含校时)
        s_serLen = 0;
      }
    } else if (s_serLen < sizeof(s_serBuf) - 1) {
      s_serBuf[s_serLen++] = c;
    }
  }

  uiLoop();   // 屏幕刷新 + 触控/按键

  delay(5);
}
