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
#include "modem_m800.h"
#include <driver/gpio.h>   // gpio_hold_dis(深睡唤醒后释放 GPIO0 hold)

enum Phase { PHASE_BLE, PHASE_WIFI };
static Phase s_phase = PHASE_BLE;
static uint32_t s_phaseStart = 0;

  // 简单 JSON 字符串字段提取器(仅用于下行配置命令)
static bool extractCmdStr(const char* json, const char* key, char* out, int outN) {
  char pat[24];
  snprintf(pat, sizeof(pat), "\"%s\"", key);
  const char* p = strstr(json, pat);
  if (!p) return false;
  p = strchr(p + strlen(pat), ':');
  if (!p) return false;
  p = strchr(p, '"');
  if (!p) return false;
  p++;
  int i = 0;
  while (*p && *p != '"' && i < outN - 1) out[i++] = *p++;
  out[i] = 0;
  return true;
}

static void emitStatusJson(bool alsoSerial) {
  ModemSnapshot ms;
  modemGetSnapshot(&ms);
  char sn[SN_LEN + 1];
  snGet(sn, sizeof(sn));
  uint32_t vMv = batteryVoltageMv();
  double vVolt = (vMv > 4300) ? 4.20 : (vMv / 1000.0);
  char latS[16], lonS[16];
  dtostrf(ms.gpsFixed ? ms.gpsLatWgs84 : 0.0, 1, 6, latS);
  dtostrf(ms.gpsFixed ? ms.gpsLonWgs84 : 0.0, 1, 6, lonS);
  char buf[260];
  int n = snprintf(buf, sizeof(buf),
    "{\"t\":\"s\",\"sn\":\"%s\",\"state\":\"%s\",\"ch\":%d,\"uptime\":%lu,"
    "\"bat\":%.2f,\"sat\":%d,\"csq4g\":%d,\"cloud\":%s,\"lat\":%s,\"lon\":%s}",
    sn, s_phase == PHASE_BLE ? "scan" : "wifi", scannerGetChannel(),
    (unsigned long)(millis() / 1000), vVolt, ms.gpsSats, ms.bars4g,
    ms.cloudLoggedIn ? "true" : "false", latS, lonS);
  if (n > 0) {
    buf[n] = 0;
    bleUartSend(buf);
    if (alsoSerial) Serial.println(buf);
  }
}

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

  // 云端账号与服务器配置: {"cmd":"cloudcfg","url":"...","url2":"...","user":"...","pass":"..."}
  if (strstr(json, "\"cloudcfg\"")) {
    char url[160] = {0}, url2[160] = {0}, user[48] = {0}, pass[64] = {0};
    extractCmdStr(json, "url", url, sizeof(url));
    extractCmdStr(json, "url2", url2, sizeof(url2));
    extractCmdStr(json, "user", user, sizeof(user));
    extractCmdStr(json, "pass", pass, sizeof(pass));
    modemSetCloudConfig(
      url[0] ? url : nullptr,
      user[0] ? user : nullptr,
      pass[0] ? pass : nullptr,
      url2[0] ? url2 : nullptr);
    bleUartSend("{\"t\":\"cloudcfg\",\"ok\":true}");
    return;
  }

  // 简单命令: {"cmd":"status"} 或 {"cmd":"gps"} 上报实时 4G/GPS/电量状态
  emitStatusJson(true);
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
  Serial.printf("\n=== %s %s%s (%s) ===\n", FW_DEVELOPER, FW_VERSION, FW_BUILD_TAG, FW_MODEL_ID);

  bleUartInit();
  bleUartSetCmdHandler(onBleCmd);

  storageInit();   // LittleFS 挂载 + 载入历史记录
  snInit();        // 设备序列号 NVS 加载(打印当前 SN)

  uiInit();   // 屏幕 + 按键/触控 + 蜂鸣器 + 状态灯
#ifndef RID_HW_V2
  // V1 H589 深睡唤醒后必须释放 GPIO0 的 hold(否则 BOOT 键保持锁定状态, 翻页/唤醒会失灵)
  gpio_hold_dis(GPIO_NUM_0);
#endif
  batteryInit();   // 电池电压 ADC
  modemInit();     // 启动 M800ZG 4G + GPS 后台任务(Core 0)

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

  // 每 5 秒向已连接的蓝牙客户端推送一次 4G/GPS/电压状态
  static uint32_t lastBleStatus = 0;
  if (bleUartConnected() && now - lastBleStatus >= 5000) {
    lastBleStatus = now;
    emitStatusJson(false);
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
