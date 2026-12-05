/**
 * H589 (LILYGO T-Display-S3) <-> 银尔达 M800ZG (4G + GPS) 硬件联调测试程序
 *
 * 接线 (仅 3 根信号线 + 供电共地):
 *   H589 GPIO12 (TX1) ---> M800ZG RXD
 *   H589 GPIO13 (RX1) ---> M800ZG TXD
 *   H589 GND          ---> M800ZG GND
 *   802050 满电电池   ---> M800ZG VIN / GND (注意正负极，不可接 5V!)
 */

#include <Arduino.h>
#include <TFT_eSPI.h>

#define PIN_LCD_PWR   15
#define PIN_M800_TX   12  // H589 TX1 -> M800ZG RXD
#define PIN_M800_RX   13  // H589 RX1 -> M800ZG TXD
#define PIN_M800_RST  11  // 可选: 接 M800ZG RST
#define PIN_KEY_IO14  14  // 按键手动刷新

TFT_eSPI tft = TFT_eSPI();
HardwareSerial Modem(1);

// 实时状态数据结构
struct Status {
  bool uartOk = false;
  uint32_t baud = 115200;
  String sim = "未知";
  String csq = "--";
  String reg = "未注册";
  bool gpsOn = false;
  String gpsFix = "搜星中...";
  String lat = "--";
  String lon = "--";
  String sats = "0";
  String lastRaw = "";
} st;

bool autoPoll = true;
uint32_t lastPollMs = 0;

// 发送 AT 指令并等待指定超时收集返回文本
String sendAT(const char* cmd, uint32_t timeoutMs = 800) {
  while (Modem.available()) Modem.read();
  Serial.printf("[TX->M800] %s\n", cmd);
  Modem.print(cmd);
  Modem.print("\r\n");

  String resp = "";
  uint32_t t0 = millis();
  while (millis() - t0 < timeoutMs) {
    while (Modem.available()) {
      char c = (char)Modem.read();
      resp += c;
    }
    if (resp.indexOf("\nOK") >= 0 || resp.indexOf("\rOK") >= 0 || resp.indexOf("ERROR") >= 0) {
      delay(20);
      while (Modem.available()) resp += (char)Modem.read();
      break;
    }
    delay(5);
  }
  resp.trim();
  if (resp.length() > 0) {
    Serial.printf("[RX<-M800] %s\n", resp.c_str());
    st.lastRaw = resp;
  } else {
    Serial.println("[RX<-M800] (无应答超时)");
  }
  return resp;
}

bool probeBaud() {
  uint32_t bauds[] = {115200, 9600};
  for (uint32_t b : bauds) {
    Modem.end();
    delay(50);
    Modem.begin(b, SERIAL_8N1, PIN_M800_RX, PIN_M800_TX);
    delay(100);
    for (int i = 0; i < 2; i++) {
      String r = sendAT("AT", 400);
      if (r.indexOf("OK") >= 0) {
        st.uartOk = true;
        st.baud = b;
        Serial.printf("\n>>> 串口握手成功! 波特率 = %u <<<\n\n", b);
        sendAT("ATE0", 400); // 关闭回显方便解析
        return true;
      }
    }
  }
  st.uartOk = false;
  return false;
}

void drawUI() {
  tft.fillScreen(TFT_BLACK);

  // 顶栏
  tft.fillRect(0, 0, 320, 26, st.uartOk ? 0x052E : 0x4800);
  tft.setTextColor(TFT_WHITE, st.uartOk ? 0x052E : 0x4800);
  tft.setTextSize(2);
  tft.setCursor(8, 5);
  if (st.uartOk) {
    tft.printf("M800ZG OK (%u)", st.baud);
  } else {
    tft.print("M800ZG NO RESP!");
  }

  tft.setTextSize(2);
  // 4G 状态区
  tft.setTextColor(TFT_CYAN, TFT_BLACK);
  tft.setCursor(8, 34);
  tft.print("[4G] SIM:");
  tft.setTextColor(st.sim == "READY" ? TFT_GREEN : TFT_YELLOW, TFT_BLACK);
  tft.print(st.sim);

  tft.setTextColor(TFT_CYAN, TFT_BLACK);
  tft.setCursor(185, 34);
  tft.print("CSQ:");
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.print(st.csq);

  tft.setTextColor(TFT_CYAN, TFT_BLACK);
  tft.setCursor(8, 58);
  tft.print("NET: ");
  tft.setTextColor(st.reg.indexOf("OK") >= 0 ? TFT_GREEN : TFT_ORANGE, TFT_BLACK);
  tft.print(st.reg);

  tft.drawFastHLine(0, 82, 320, 0x39E7);

  // GPS 状态区
  tft.setTextColor(TFT_YELLOW, TFT_BLACK);
  tft.setCursor(8, 88);
  tft.printf("[GPS] %s  SAT:%s", st.gpsFix.c_str(), st.sats.c_str());

  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setCursor(8, 114);
  tft.printf("LAT: %s", st.lat.c_str());
  tft.setCursor(8, 136);
  tft.printf("LON: %s", st.lon.c_str());

  tft.setTextSize(1);
  tft.setTextColor(0x9CF3, TFT_BLACK);
  tft.setCursor(8, 158);
  tft.print("TX=IO12  RX=IO13  |  IO14=Refresh  USB=AT Pass");
}

void pollOnce() {
  if (!st.uartOk) {
    probeBaud();
    if (!st.uartOk) {
      drawUI();
      return;
    }
  }

  // 1. SIM 卡状态
  String r = sendAT("AT+CPIN?", 500);
  if (r.indexOf("READY") >= 0) st.sim = "READY";
  else if (r.indexOf("ERROR") >= 0) st.sim = "NO SIM";
  else if (r.length() == 0) { st.uartOk = false; drawUI(); return; }

  // 2. 4G 信号 CSQ
  r = sendAT("AT+CSQ", 500);
  int p = r.indexOf("+CSQ:");
  if (p >= 0) {
    int c1 = r.indexOf(',', p);
    if (c1 > p) st.csq = r.substring(p + 5, c1);
    st.csq.trim();
  }

  // 3. 4G 注册状态 (CEREG)
  r = sendAT("AT+CEREG?", 500);
  if (r.indexOf(",1") >= 0) st.reg = "4G OK(Local)";
  else if (r.indexOf(",5") >= 0) st.reg = "4G OK(Roam)";
  else if (r.indexOf(",2") >= 0) st.reg = "Searching...";
  else st.reg = "Not Reg";

  // 4. 开启 GPS 并查询坐标
  if (!st.gpsOn) {
    r = sendAT("AT+QGPS=1", 600);
    if (r.indexOf("OK") >= 0 || r.indexOf("504") >= 0 || r.indexOf("516") >= 0) {
      st.gpsOn = true; // 504/516 通常表示 GNSS 已开启
    }
  }

  r = sendAT("AT+QGPSLOC=2", 700);
  int gp = r.indexOf("+QGPSLOC:");
  if (gp >= 0) {
    st.gpsFix = "FIXED!";
    // 格式: +QGPSLOC: <UTC>,<lat>,<lon>,<hdop>,<alt>,<fix>,<cog>,<spkm>,<spkn>,<date>,<nsat>
    String line = r.substring(gp + 9);
    int nl = line.indexOf('\n');
    if (nl > 0) line = line.substring(0, nl);
    line.trim();
    // 按逗号拆字段
    String parts[12];
    int idx = 0, start = 0;
    for (int i = 0; i <= (int)line.length() && idx < 12; i++) {
      if (i == (int)line.length() || line[i] == ',') {
        parts[idx++] = line.substring(start, i);
        start = i + 1;
      }
    }
    if (idx >= 3) { st.lat = parts[1]; st.lon = parts[2]; }
    if (idx >= 11) { st.sats = parts[10]; }
  } else {
    st.gpsFix = st.gpsOn ? "Searching..." : "GPS InitErr";
  }

  drawUI();
}

void setup() {
  Serial.begin(115200);
  delay(800);
  Serial.println("\n=== H589 <-> M800ZG 4G+GPS 硬件联调测试 ===");
  Serial.println("接线: H589 GPIO12->RXD, GPIO13->TXD, GND<->GND");
  Serial.println("在串口发送任意 AT 指令将直接透传给 M800ZG; 发 pause/resume 控制自动轮询\n");

  pinMode(PIN_LCD_PWR, OUTPUT);
  digitalWrite(PIN_LCD_PWR, HIGH);
  delay(50);

  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, HIGH);

  tft.init();
  tft.setRotation(1);
  tft.setSwapBytes(false);
  tft.fillScreen(TFT_BLACK);

  pinMode(PIN_KEY_IO14, INPUT_PULLUP);

  drawUI();
  probeBaud();
  pollOnce();
  lastPollMs = millis();
}

String usbLine = "";

void loop() {
  // 1. 电脑串口 -> 透传给 M800ZG (或本地控制命令)
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n') {
      usbLine.trim();
      if (usbLine.length() > 0) {
        if (usbLine.equalsIgnoreCase("pause")) {
          autoPoll = false;
          Serial.println("[SYS] 已暂停自动轮询，现在可纯手工发 AT 指令");
        } else if (usbLine.equalsIgnoreCase("resume")) {
          autoPoll = true;
          Serial.println("[SYS] 已恢复自动轮询");
        } else {
          sendAT(usbLine.c_str(), 1200);
        }
        usbLine = "";
      }
    } else {
      usbLine += c;
    }
  }

  // 2. 非轮询期间把 M800ZG 主动吐出的数据转发到电脑串口
  while (Modem.available()) {
    Serial.write(Modem.read());
  }

  // 3. 按下 IO14 按钮立即刷新一次
  if (digitalRead(PIN_KEY_IO14) == LOW) {
    delay(50);
    if (digitalRead(PIN_KEY_IO14) == LOW) {
      pollOnce();
      lastPollMs = millis();
      while (digitalRead(PIN_KEY_IO14) == LOW) delay(10);
    }
  }

  // 4. 每 4 秒自动轮询一次
  if (autoPoll && millis() - lastPollMs >= 4000) {
    lastPollMs = millis();
    pollOnce();
  }
}
