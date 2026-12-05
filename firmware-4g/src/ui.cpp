// 屏幕 UI: T-Display S3 (ST7789 170x320 竖屏)
// 中文用 U8g2_for_TFT_eSPI (文泉驿 12px), ASCII/图形用 TFT_eSPI
// 交互: 左右滑翻页 / BOOT 键翻页兜底
#include "ui.h"
#include "scanner.h"
#include "clock.h"
#include "battery.h"
#include "device_sn.h"   // 设备序列号(NVS)
#include "buzzer.h"      // 蜂鸣器提示音(新目标叮咚/超高告警)
#include "modem_m800.h"  // 4G + GPS 模组状态
#include <Arduino.h>
#include <TFT_eSPI.h>
#include <U8g2_for_TFT_eSPI.h>
#include "ui_touch.h"
#include <esp_sleep.h>   // esp_deep_sleep_start / esp_sleep_enable_ext0_wakeup
#include <driver/gpio.h>  // gpio_hold_en(深睡期间保持按键上拉, 防悬空假唤醒)

#define SCREEN_W 320
#define SCREEN_H 170

// ===== 背光省电: 连续 10 分钟无侦测数据 → 亮度降 40%(保持 60%), 收到数据立即恢复 =====
#define UI_BL_CH        0        // LEDC 通道
#define UI_BL_FREQ      5000     // 5kHz PWM, 避免屏闪
#define UI_BL_RES       8        // 8bit 分辨率 0-255
#define UI_BRIGHT_FULL  255      // 全亮
#define UI_BRIGHT_DIM   153      // 255*60% ≈ 153 (降低 40%)
#define UI_DIM_DELAY_MS 600000UL // 连续无数据 10 分钟后降亮 (正式版; 快速验证可临时改 10000UL)

static TFT_eSPI tft;
static U8g2_for_TFT_eSPI u8g2;

static int s_page = 0;            // 当前显示第几架 (0-based)
static uint32_t s_lastRefresh = 0;

// 背光状态(全局, 让 drawIdle 检测变化后画"省电"标签)
static bool s_dimmed = false;

// ---------- 工具 ----------
static void ctext(int x, int y, uint16_t color, const char* s) {
  u8g2.setForegroundColor(color);
  u8g2.setCursor(x, y);
  u8g2.print(s);
}

// ===== 机型识别 =====
// 优先查 PMC 库(SN 第 5-8 位 → 大疆具体型号, 逆向自潮鹰 PMC 库);
// 未命中则按 UAType 显示形态类别(F3411 标准不含型号名)
#include "pmc_db.h"

static const char* modelName(const RidTarget* t) {
  const char* m = pmcModel(t->id);
  if (m) return m;
  switch (t->uaType) {
    case 1: return "固定翼";
    case 2: return "多旋翼";      // F3411 定义 Helicopter/Multirotor, 消费级几乎都是多旋翼
    case 3: return "陀螺机";
    case 4: return "垂直起降";
    case 5: return "飞艇";
    default: return "未知机型";
  }
}

static const char* statusText(const RidTarget* t) {
  switch (t->status) {
    case 1: return "地面";
    case 2: return "空中";
    case 3: return "紧急";
    default: return "未知";
  }
}
static uint16_t statusColor(const RidTarget* t) {
  if (t->status == 3) return TFT_RED;
  if (t->status == 2) return 0x07E0;   // 绿
  return 0x7BEF;                        // 灰
}

// 信号柱: rssi -90..-40 → 1..5 格
static int rssiBars(int rssi) {
  int b = (rssi + 90) / 10;
  if (b < 0) b = 0;
  if (b > 5) b = 5;
  return b;
}

// 右上角电量/充电状态文本 (返回是否低电量)
static bool batteryLabel(char* buf, int n) {
  uint32_t v = batteryVoltageMv();
  int pct = batteryPercent(v);
  // 显示滞后(死区): 电量变化 <3% 保持旧值 —— 消除"一会多一会少"的视觉跳动
  // (射频相位切换导致电压小范围波动, 3% ≈ 24mV, 足以吃掉正常噪声)
  static int s_lastPct = -1;
  if (s_lastPct >= 0 && abs(pct - s_lastPct) < 3) pct = s_lastPct;
  s_lastPct = pct;
  if (pct < 0) { snprintf(buf, n, "充电中"); return false; }
  snprintf(buf, n, "电量:%d%%", pct);
  return pct < 20;   // 低电量红色
}

// ---------- 各界面 ----------
static bool s_forceIdleRedraw = false;   // 从目标页切回 idle 时强制重绘(否则脏检查跳过导致残留目标画面)

static void drawIdle() {
  // ===== 脏检查: 内容没变化就不重绘(避免 4Hz 全屏 fillScreen 导致闪屏) =====
  static int lastCh = -1;
  static uint32_t lastMin = 0xFFFFFFFF;
  static char lastBat[12] = "";
  static bool lastBatLow = false;
  static bool lastPaused = false;
  static bool lastDimmed = false;
  static int lastBars4g = -1;
  static bool lastCloudOk = false;
  static int lastSats = -1;
  bool forced = false;
  if (s_forceIdleRedraw) {   // 页面从目标页切回: 强制清屏重绘
    s_forceIdleRedraw = false;
    forced = true;
    lastCh = -1;
    lastMin = 0xFFFFFFFF;
    lastDimmed = !s_dimmed;   // 强制重画省电标签
  }
  ModemSnapshot ms;
  modemGetSnapshot(&ms);
  int ch = scannerGetChannel();
  uint32_t min = millis() / 60000;
  char bat[12];
  bool batLow = batteryLabel(bat, sizeof(bat));
  bool paused = scannerPaused();
  bool netChanged = (ms.bars4g != lastBars4g || ms.cloudLoggedIn != lastCloudOk || ms.gpsSats != lastSats);
  bool changed = (forced || ch != lastCh || min != lastMin ||
                  strcmp(bat, lastBat) != 0 || batLow != lastBatLow ||
                  paused != lastPaused || netChanged ||
                  s_dimmed != lastDimmed);   // 背光降亮/恢复 触发重画
  // 保存"本次之前"的旧值(用于判断是否需要全屏重绘/局部刷新)
  bool first = (lastCh < 0);
  int oldCh = lastCh;
  uint32_t oldMin = lastMin;
  char oldBat[12];
  strcpy(oldBat, lastBat);
  bool oldDimmed = lastDimmed;
  lastCh = ch; lastMin = min;
  strcpy(lastBat, bat); lastBatLow = batLow; lastPaused = paused;
  lastBars4g = ms.bars4g; lastCloudOk = ms.cloudLoggedIn; lastSats = ms.gpsSats;
  lastDimmed = s_dimmed;
  if (!changed) return;

  // 顶栏/中央提示只在首次或电量/暂停状态变化时全屏重绘; 仅 4G/GPS 变化时重绘顶栏; 信道小变化只刷底部区域
  bool fullRedraw = (first || forced || strcmp(bat, oldBat) != 0 || batLow != lastBatLow || paused != lastPaused);
  if (fullRedraw) {
    tft.fillScreen(TFT_BLACK);
  }
  if (fullRedraw || netChanged) {
    tft.fillRect(0, 0, SCREEN_W, 18, TFT_BLACK);
    // ===== 顶部状态栏 (x: 0-320, y: 0-14) =====
    u8g2.setFont(u8g2_font_wqy12_t_gb2312);
    ctext(4, 14, 0x7BEF, "RID Detect");
    // 4G 云端与信号显示
    char netTag[24];
    snprintf(netTag, sizeof(netTag), "4G:%d格 %s", ms.bars4g, ms.cloudLoggedIn ? "云端" : (ms.netReg ? "已连" : "搜网"));
    ctext(76, 14, ms.cloudLoggedIn ? 0x07E0 : (ms.netReg ? 0x07FF : 0xFD20), netTag);
    // GPS 卫星
    char gpsTag[20];
    if (ms.gpsFixed) snprintf(gpsTag, sizeof(gpsTag), "GPS:%d", ms.gpsSats);
    else snprintf(gpsTag, sizeof(gpsTag), "搜星中");
    ctext(174, 14, ms.gpsFixed ? 0x07E0 : 0x7BEF, gpsTag);
    // 背光降亮提示
    if (s_dimmed) ctext(226, 14, 0xFFE0, "省电");
    // 右上角: 电量/充电中 (低电量红色)
    ctext(272, 14, batLow ? TFT_RED : 0x07E0, bat);
    tft.setTextDatum(TL_DATUM);
    tft.setTextFont(2);
    tft.setTextColor(0x7BEF, TFT_BLACK);
    tft.drawLine(0, 18, SCREEN_W, 18, 0x1082);
  }
  if (fullRedraw) {

    // ===== 中央提示 (wqy16 gb2312 大字 16px) =====
    u8g2.setFont(u8g2_font_wqy16_t_gb2312);
    u8g2.setForegroundColor(paused ? TFT_RED : 0x7BEF);
    u8g2.setFontMode(1);   // 透明背景
    if (paused) {
      // "侦测已停止" 5 字 × 16px ≈ 80px, 居中起点 (320-80)/2 = 120
      u8g2.setCursor(120, 100);
      u8g2.print(F("侦测已停止"));
    } else {
      // "侦测中" 3 字 × 16px ≈ 48px, 居中起点 (320-48)/2 = 136
      u8g2.setCursor(136, 100);
      u8g2.print(F("侦测中"));
    }

    // 全屏已清: 强制底部三段重画(否则下面的段判断会因值未变而跳过)
    oldCh = -999;
    oldMin = 0xFFFFFFFF;
  }

  // ===== 底部信息: 三段独立局部刷新, 只擦变化的那段(彻底不闪) =====
  char buf[48];
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);
  u8g2.setForegroundColor(0x7BEF);
  // 段1: 信道 (只擦 0-108 区域)
  if (ch != oldCh) {
    tft.fillRect(0, 148, 108, SCREEN_H - 148, TFT_BLACK);
    snprintf(buf, sizeof(buf), "信道:%d", ch);
    u8g2.setCursor(4, 164); u8g2.print(buf);
  }
  // 段2: 运行 (只擦 110-215 区域, 分钟粒度)
  if (min != oldMin) {
    tft.fillRect(110, 148, 105, SCREEN_H - 148, TFT_BLACK);
    uint32_t up = millis() / 1000;
    if (up < 3600) snprintf(buf, sizeof(buf), "运行:%lu分", (unsigned long)(up / 60));
    else snprintf(buf, sizeof(buf), "运行:%lu时", (unsigned long)(up / 3600));
    u8g2.setCursor(110, 164); u8g2.print(buf);
  }
  // 段3: 蓝牙 (内容不变, 仅首次或全屏重绘时画一次)
  if (first || oldCh == -999) {
    u8g2.setCursor(220, 164); u8g2.print("蓝牙:开");
  }
}

static void drawTarget(const RidTarget* t, int idx, int total) {
  bool danger = (t->alt > 120.0f);
  uint16_t warnCol = danger ? TFT_RED : TFT_WHITE;

  // ===== 脏检查: 仅在 idx/total/rssi(粗)/alt(粗)/lastSeen(秒级) 变化时才全屏重画 =====
  // 防止侦测到飞机时 400ms 一次 fillScreen 导致的"严重闪屏"——
  // 数据高频刷新时(rssi 跳、alt 跳)仍会 fillScreen, 但平稳时基本不重画
  static int prevIdx = -1, prevTotal = -1;
  static int prevRssi = INT_MIN, prevAlt = INT_MIN;
  static uint32_t prevSeenSec = 0;
  static char prevId[21] = "";
  int curRssi = (int)t->rssi;
  int curAlt = (int)t->alt;
  uint32_t curSeenSec = (uint32_t)(millis() / 1000 - t->lastSeen);
  bool idChanged = strcmp(t->id, prevId) != 0;
  bool changed = (idx != prevIdx || total != prevTotal ||
                  curRssi != prevRssi || curAlt != prevAlt ||
                  curSeenSec != prevSeenSec || idChanged);
  prevIdx = idx; prevTotal = total; prevRssi = curRssi; prevAlt = curAlt;
  prevSeenSec = curSeenSec;
  strncpy(prevId, t->id, sizeof(prevId) - 1); prevId[sizeof(prevId) - 1] = 0;
  if (!changed) return;

  tft.fillScreen(TFT_BLACK);

  // ===== 顶部状态栏 (y: 0-18): RID + 信号格 + 电量 =====
  tft.setTextDatum(TL_DATUM);
  tft.setTextFont(2);
  tft.setTextColor(0x7BEF, TFT_BLACK);
  tft.drawString("RID", 4, 4);
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);
  char bat[12];
  bool batLow = batteryLabel(bat, sizeof(bat));
  ctext(272, 14, batLow ? TFT_RED : 0x07E0, bat);
  // 顶部中间: 信号格(缩小版, 替代 RSSI 数字)
  int bars = rssiBars((int)t->rssi);
  for (int i = 0; i < 5; i++) {
    int h = 3 + i * 2;
    tft.fillRect(148 + i * 9, 15 - h, 6, h, i < bars ? 0x07E0 : 0x39E7);
  }
  tft.drawLine(0, 18, SCREEN_W, 18, 0x1082);

  // ===== 机型 (wqy16 放大, 超 120m 红色) + 状态(无实际值不显示) =====
  u8g2.setFont(u8g2_font_wqy16_t_gb2312);
  ctext(4, 40, warnCol, modelName(t));
  if (t->status != -1) {
    uint16_t sc = statusColor(t);
    tft.fillCircle(150, 32, 3, sc);
    u8g2.setFont(u8g2_font_wqy12_t_gb2312);
    ctext(158, 34, sc, statusText(t));
  }

  // ===== 右上角: 超限告警(红色闪烁) / 无告警显示在线时长 =====
  bool anyDanger = false;
  for (int i = 0; i < total; i++) {
    const RidTarget* tt = scannerTargetAt(i);
    if (tt && tt->alt > 120.0f) { anyDanger = true; break; }
  }
  if (anyDanger) {
    if ((millis() / 500) & 1) {   // 500ms 交替闪烁
      u8g2.setFont(u8g2_font_wqy16_t_gb2312);
      ctext(204, 32, TFT_RED, "发现超限无人机");
    }
  } else {
    char onl[24];
    snprintf(onl, sizeof(onl), "在线 %lus", (unsigned long)(millis() / 1000 - t->lastSeen));
    u8g2.setFont(u8g2_font_wqy12_t_gb2312);
    ctext(244, 32, 0x7BEF, onl);
  }

  // ===== SN (font 2: "SN:" + 20 字符, 8px 宽字符紧凑) =====
  char idb[32];
  snprintf(idb, sizeof(idb), "SN:%s", t->id[0] ? t->id : "?");
  tft.setTextFont(2);
  tft.setTextColor(0xBDF7, TFT_BLACK);
  tft.drawString(idb, 4, 56);

  // ===== 经度/纬度 (wqy16, 6 位小数; 0 = 无效坐标显示 --, 不再显示 0.000000 / -100.000000) =====
  char pos[40];
  if (t->lon == 0) snprintf(pos, sizeof(pos), "经度:--");
  else snprintf(pos, sizeof(pos), "经度:%.6f", t->lon);
  u8g2.setFont(u8g2_font_wqy16_t_gb2312);
  ctext(4, 92, 0xBDF7, pos);
  if (t->lat == 0) snprintf(pos, sizeof(pos), "纬度:--");
  else snprintf(pos, sizeof(pos), "纬度:%.6f", t->lat);
  ctext(4, 118, 0xBDF7, pos);

  // ===== 高度/速度 (wqy16 一行, 高度 1 位小数[RID 数据 0.5m 步进], 超 120m 红色; alt==0 显示 --) =====
  char altb[48];
  if (t->alt == 0) snprintf(altb, sizeof(altb), "高度 --  速度 %.0fm/s", t->spd);
  else snprintf(altb, sizeof(altb), "高度 %.1fm  速度 %.0fm/s", t->alt, t->spd);
  ctext(4, 142, danger ? TFT_RED : 0xBDF7, altb);

  // ===== 底部 (y: 162): 左 信道/运行, 右 无人机数量(带中文) =====
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);
  char line[40];
  snprintf(line, sizeof(line), "信道:%d 运行:%lu分", scannerGetChannel(),
           (unsigned long)((millis() / 1000) / 60));
  ctext(4, 162, 0x7BEF, line);
  char pg[32];
  snprintf(pg, sizeof(pg), "无人机:%d架 %d/%d", total, idx + 1, total);
  ctext(216, 162, 0x07E0, pg);
}

// ===== 设备信息页 (左右滑到最后一页: SN / 固件版本 / 开发者 / 型号) =====
// 脏检查: 内容几乎全静态, 只在首次进入/电量变化/强制重绘时才全屏刷新,
// 避免 400ms 一次 fillScreen 导致闪烁 + 触控手势被吞
static bool s_infoDrawn = false;   // 信息页是否已绘制过(离开时由 uiLoop 重置)

static void drawInfo() {
  static char lastBat[12] = "";
  static bool lastBatLow = false;
  char bat[12];
  bool batLow = batteryLabel(bat, sizeof(bat));
  bool changed = !s_infoDrawn || strcmp(bat, lastBat) != 0 || batLow != lastBatLow;
  if (!changed) return;
  strcpy(lastBat, bat); lastBatLow = batLow;

  tft.fillScreen(TFT_BLACK);

  // 顶部状态栏
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);
  ctext(4, 14, 0x7BEF, "RID 侦测器");
  ctext(272, 14, batLow ? TFT_RED : 0x07E0, bat);
  tft.drawLine(0, 18, SCREEN_W, 18, 0x1082);

  // 设备信息 (wqy16 标题 + wqy12 内容)
  u8g2.setFont(u8g2_font_wqy16_t_gb2312);
  ctext(4, 46, TFT_WHITE, "设备信息");

  // 序列号 (TFT font 2 紧凑显示 12 位)
  char sn[SN_LEN + 1];
  snGet(sn, sizeof(sn));
  char snLine[32];
  snprintf(snLine, sizeof(snLine), "SN:%s", sn);
  tft.setTextFont(2);
  tft.setTextColor(0xBDF7, TFT_BLACK);
  tft.drawString(snLine, 4, 62);

  // 型号 / 固件版本 / 4G 与 GPS 状态 (wqy12)
  ModemSnapshot ms;
  modemGetSnapshot(&ms);
  u8g2.setFont(u8g2_font_wqy12_t_gb2312);
  ctext(4, 90, 0xBDF7, "型号:H589+ 4G/GPS 侦测器");
  char ver[48];
  snprintf(ver, sizeof(ver), "固件:%s%s  4G:%s(%d格)",
           FW_VERSION, FW_BUILD_TAG,
           ms.cloudLoggedIn ? "云端在线" : (ms.cloudConfigured ? (ms.netReg ? "已注册" : "搜网") : "未配账号"),
           ms.bars4g);
  ctext(4, 110, ms.cloudLoggedIn ? 0x07E0 : 0xBDF7, ver);
  char gpsInfo[64];
  if (ms.gpsFixed) {
    snprintf(gpsInfo, sizeof(gpsInfo), "GPS:%d星 %.4f,%.4f  上传:%u",
             ms.gpsSats, ms.gpsLatWgs84, ms.gpsLonWgs84, (unsigned)ms.uploadCount);
  } else {
    snprintf(gpsInfo, sizeof(gpsInfo), "GPS:%s  上传:%u  %s",
             ms.uartOk ? "搜星中" : "未接M800", (unsigned)ms.uploadCount, ms.lastErr);
  }
  ctext(4, 130, 0xBDF7, gpsInfo);

  // 底部翻页提示
  ctext(4, 162, 0x7BEF, "左右滑循环 · BOOT回首页");
  s_infoDrawn = true;
}

// ---------- 对外接口 ----------
// ===== BOOT 键 (GPIO0) 硬件中断采样 =====
// 目标页重绘(fillScreen + u8g2 中文 + 二维码)单帧可达 200-500ms,
// 轮询 digitalRead 会被重绘阻塞而吞键("连点4-5次后卡住几秒"根因)。
// 改用 GPIO0 FALLING 中断: 中断不依赖主循环, 重绘再久按键也不丢, 只计数
static volatile uint32_t s_bootCount = 0;   // 中断计数(未处理按键数)
static uint32_t s_bootLastProc = 0;         // 上次处理时刻(连按节流)

void IRAM_ATTR uiBootIsr() {
  s_bootCount++;
}

void uiInit() {
  // GPIO15 = LCD 电源开关, 必须先拉高(LILYGO T-Display S3 官方要求)
  pinMode(15, OUTPUT);
  digitalWrite(15, HIGH);
  delay(50);
  tft.init();
  // Type-C 在右侧时(横屏查看方向): setRotation(1) 顺时针 90° → 渲染 320x170
  tft.setRotation(1);
  // 背光: LEDC PWM 接管 GPIO38, 支持亮度调节(tft.init 内部只是 digitalWrite 拉高, 无法调光)
  ledcSetup(UI_BL_CH, UI_BL_FREQ, UI_BL_RES);
  ledcAttachPin(TFT_BL, UI_BL_CH);
  ledcWrite(UI_BL_CH, UI_BRIGHT_FULL);
  tft.fillScreen(TFT_BLACK);
  // 8-bit parallel: ESP32-S3 实际测试 setSwapBytes(false) 颜色正确
  tft.setSwapBytes(false);
  u8g2.begin(tft);
  u8g2.setFontMode(1);
  uiTouchInit();
  pinMode(0, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(0), uiBootIsr, FALLING);   // BOOT 按下(低)触发
  buzzerInit();   // 蜂鸣器 GPIO(BUZZER_ENABLE=0 时 no-op)
  Serial.println("[ui] 屏幕初始化 OK (320x170 横屏, Type-C 在右)");
  Serial.printf("[ui] 背光省电已启用: 连续 %u 秒无侦测数据 → 亮度降 40%%\n", UI_DIM_DELAY_MS / 1000);
#if BUZZER_ENABLE
  Serial.println("[ui] 蜂鸣器已启用: 新目标叮咚两声 / 超高(>120m)告警音");
#endif
}

void uiLoop() {
  buzzerUpdate();   // 推进蜂鸣器音序(非阻塞, 无蜂鸣器时 no-op)
  // ===== 背光省电: 侦测中且连续 10 分钟无数据 → 降亮 40%; 收到数据/暂停侦测 → 恢复全亮 =====
  {
    bool paused = scannerPaused();
    uint32_t since = (uint32_t)(millis() - scannerLastDataMs());   // 无符号减法抗回绕
    bool wantDim = !paused && since >= UI_DIM_DELAY_MS;
    if (wantDim != s_dimmed) {
      s_dimmed = wantDim;
      ledcWrite(UI_BL_CH, wantDim ? UI_BRIGHT_DIM : UI_BRIGHT_FULL);
      Serial.printf("[ui] 背光 %s (距最后数据 %lus)\n",
                    wantDim ? "降亮 60%" : "恢复全亮", since / 1000);
    }
  }

  static bool s_wasTarget = false;   // 上一帧是否处于目标页(用于切回 idle 时强制重绘)
  // 触控: 左右滑翻页 (目标页 0..total-1 + 信息页 total) —— 全页循环
  int g = uiTouchPoll();
  int total = scannerTargetCount();
  int pages = (total > 0 ? total : 1) + 1;   // 目标页(或 idle) + 设备信息页
  bool swiped = false;
  if (g == UI_SWIPE_LEFT) { s_page++; if (s_page >= pages) s_page = 0; swiped = true; }
  else if (g == UI_SWIPE_RIGHT) { s_page--; if (s_page < 0) s_page = pages - 1; swiped = true; }
  if (swiped) {
    // 翻页后 80ms 内重绘(不立即 —— 立即全屏重绘会让 uiLoop 单帧耗时暴涨,
    // 快速连按时 fillScreen 期间按键采样被吞 → "连点5次后没反应几秒")
    s_lastRefresh = millis() - 80;
    s_infoDrawn = false;
    s_forceIdleRedraw = true;
  }

  // BOOT 键翻页: GPIO0 中断计数 → 主循环节流处理(60ms/次, 支持快速连按)
  // 中断方案: 重绘期间(200-500ms)按键不丢, 只累计计数, 主循环空闲时依次翻页
  if (s_bootCount > 0 && millis() - s_bootLastProc >= 60) {
    s_bootLastProc = millis();
    s_bootCount--;
    if (s_page == pages - 1) {
      s_page = 0;   // 信息页 BOOT 键 → 回首页
    } else {
      s_page++;
      if (s_page >= pages) s_page = 0;
    }
    // 80ms 内重绘(不立即, 避免单帧重绘风暴)
    s_lastRefresh = millis() - 80;
    s_infoDrawn = false;
    s_forceIdleRedraw = true;
  }

  // ===== Button 2 (GPIO14) 两态: 单击回主页 / 长按 2s 深睡 (双击停止侦测已按用户要求移除) =====
  static bool b2Down = false;
  static uint32_t b2DownAt = 0;
  bool b2 = (digitalRead(14) == LOW);          // 按下=低(内部上拉)
  if (b2 && !b2Down) {
    b2Down = true;
    b2DownAt = millis();
  } else if (!b2 && b2Down) {
    b2Down = false;
    if (millis() - b2DownAt < 600) {
      // 单击(<0.6s) → 立即返回主页(不再等 400ms 双击判定, 响应更快更灵敏)
      s_page = 0;
      s_lastRefresh = 0;
      s_infoDrawn = false;
      s_forceIdleRedraw = true;
      Serial.println("[ui] Button2 单击 → 返回主页");
    }
  } else if (b2 && b2Down && millis() - b2DownAt > 2000) {
    // 长按 2s → 深度睡眠 (等效关机)
    b2Down = false;
    Serial.println("[ui] 长按关机 → 深度睡眠");
    // 唤醒方式: 按 BOOT(GPIO0) 亮屏 —— 按下 = 低电平唤醒 (松开 Button2 不再唤醒)
    // 深睡前 hold 住 GPIO0 内部上拉, 防止深睡释放上拉导致引脚悬空、电平随机
    // 注: deep sleep 唤醒不属于上电复位, 不检查 strapping pin, GPIO0 低电平唤醒不会进下载模式
    esp_sleep_enable_ext0_wakeup(GPIO_NUM_0, 0);
    gpio_hold_en(GPIO_NUM_0);
    esp_deep_sleep_start();
  }

  //  定时刷新 (idle 页有脏检查, 基本不重绘; target 页 400ms 全屏重绘)
  uint32_t now = millis();
  if (now - s_lastRefresh < 400) return;
  s_lastRefresh = now;

  total = scannerTargetCount();
  pages = (total > 0 ? total : 1) + 1;
  if (s_page >= pages) s_page = 0;

  if (s_page == pages - 1) {
    // 最后一页: 设备信息页(SN/版本/开发者)
    s_wasTarget = false;
    drawInfo();
  } else {
    // 非信息页: 重置信息页绘制标志(下次进入强制重绘)
    if (s_infoDrawn) s_infoDrawn = false;
    if (scannerPaused() || total <= 0) {
      // 暂停侦测 或 无目标 → 空闲页(暂停时显示"侦测已停止")
      if (s_wasTarget) s_forceIdleRedraw = true;   // 从目标页切回: 强制重绘
      s_wasTarget = false;
      drawIdle();
    } else {
      s_wasTarget = true;
      const RidTarget* t = scannerTargetAt(s_page);
      if (!t) return;
      drawTarget(t, s_page, total);
    }
  }
}
