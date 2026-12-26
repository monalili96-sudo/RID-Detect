// modem_m800.cpp - 银尔达 M800ZG (EG800Z-CN) 4G + GNSS + CloudBase HTTPS 对接实现
// 使用独立 FreeRTOS 任务运行在 Core 0，避免 AT 阻塞 WiFi/BLE RID 扫描与屏幕 UI。
#include "modem_m800.h"
#include "config.h"
#include "rid_targets.h"
#include "battery.h"
#include "clock.h"
#include "device_sn.h"

#include <Arduino.h>
#include <Preferences.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>

// ================= WGS-84 <-> GCJ-02 纠偏 =================
static bool outOfChina(double lat, double lon) {
  return lon < 72.004 || lon > 137.8347 || lat < 0.8293 || lat > 55.8271;
}

static double transformLat(double x, double y) {
  double ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(fabs(x));
  ret += (20.0 * sin(6.0 * x * M_PI) + 20.0 * sin(2.0 * x * M_PI)) * 2.0 / 3.0;
  ret += (20.0 * sin(y * M_PI) + 40.0 * sin(y / 3.0 * M_PI)) * 2.0 / 3.0;
  ret += (160.0 * sin(y / 12.0 * M_PI) + 320.0 * sin(y * M_PI / 30.0)) * 2.0 / 3.0;
  return ret;
}

static double transformLon(double x, double y) {
  double ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(fabs(x));
  ret += (20.0 * sin(6.0 * x * M_PI) + 20.0 * sin(2.0 * x * M_PI)) * 2.0 / 3.0;
  ret += (20.0 * sin(x * M_PI) + 40.0 * sin(x / 3.0 * M_PI)) * 2.0 / 3.0;
  ret += (150.0 * sin(x / 12.0 * M_PI) + 300.0 * sin(x / 30.0 * M_PI)) * 2.0 / 3.0;
  return ret;
}

void coordWgs84ToGcj02(double wLat, double wLon, double* gLat, double* gLon) {
  if (fabs(wLat) < 0.001 && fabs(wLon) < 0.001) {
    *gLat = 0.0; *gLon = 0.0; return;
  }
  if (outOfChina(wLat, wLon)) {
    *gLat = wLat; *gLon = wLon; return;
  }
  const double a = 6378245.0;
  const double ee = 0.00669342162296594323;
  double dLat = transformLat(wLon - 105.0, wLat - 35.0);
  double dLon = transformLon(wLon - 105.0, wLat - 35.0);
  double radLat = wLat / 180.0 * M_PI;
  double magic = sin(radLat);
  magic = 1.0 - ee * magic * magic;
  double sqrtMagic = sqrt(magic);
  dLat = (dLat * 180.0) / ((a * (1.0 - ee)) / (magic * sqrtMagic) * M_PI);
  dLon = (dLon * 180.0) / (a / sqrtMagic * cos(radLat) * M_PI);
  *gLat = wLat + dLat;
  *gLon = wLon + dLon;
}

static float haversineM(double lat1, double lon1, double lat2, double lon2) {
  const double R = 6371000.0;
  double dLat = (lat2 - lat1) * M_PI / 180.0;
  double dLon = (lon2 - lon1) * M_PI / 180.0;
  double a = sin(dLat / 2) * sin(dLat / 2) +
             cos(lat1 * M_PI / 180.0) * cos(lat2 * M_PI / 180.0) *
             sin(dLon / 2) * sin(dLon / 2);
  return (float)(R * 2.0 * atan2(sqrt(a), sqrt(1.0 - a)));
}

#if M800_ENABLE

// ================= 状态与线程间通信 =================
struct UploadItem {
  char uaId[21];
  int uaType;
  double lat;
  double lon;
  float alt;
  float spd;
  int rssi;
  uint64_t deviceTsSec;
};

static HardwareSerial Modem(1);
static QueueHandle_t s_uploadQ = nullptr;
static portMUX_TYPE s_snapMux = portMUX_INITIALIZER_UNLOCKED;
static ModemSnapshot s_snap = {};

static String s_cloudUrl = CLOUD_BASE_URL;
static String s_cloudFallbackUrl = CLOUD_FALLBACK_URL;
static String s_cloudUser = CLOUD_DEFAULT_USER;
static String s_cloudPass = CLOUD_DEFAULT_PASS;
static String s_cloudTokens[2] = { "", "" }; // [0]=主用CloudBase, [1]=备用GCP
static volatile bool s_cfgDirty = false;
static uint32_t s_batchSeq = 0;

static void updateSnap(const ModemSnapshot& src) {
  portENTER_CRITICAL(&s_snapMux);
  s_snap = src;
  portEXIT_CRITICAL(&s_snapMux);
}

void modemGetSnapshot(ModemSnapshot* out) {
  if (!out) return;
  portENTER_CRITICAL(&s_snapMux);
  *out = s_snap;
  portEXIT_CRITICAL(&s_snapMux);
}

void modemSetCloudConfig(const char* url, const char* user, const char* pass, const char* fallbackUrl) {
  Preferences p;
  p.begin("cloud", false);
  portENTER_CRITICAL(&s_snapMux);
  if (url && url[0]) { s_cloudUrl = url; p.putString("url", s_cloudUrl); }
  if (fallbackUrl && fallbackUrl[0]) { s_cloudFallbackUrl = fallbackUrl; p.putString("url2", s_cloudFallbackUrl); }
  if (user) { s_cloudUser = user; p.putString("user", s_cloudUser); }
  if (pass && pass[0]) { s_cloudPass = pass; p.putString("pass", s_cloudPass); }
  s_cloudTokens[0] = "";
  s_cloudTokens[1] = "";
  p.putString("token0", "");
  p.putString("token1", "");
  s_cfgDirty = true;
  portEXIT_CRITICAL(&s_snapMux);
  p.end();
  Serial.printf("[4G] 已更新双云配置 primary=%s fallback=%s user=%s\n",
    s_cloudUrl.c_str(), s_cloudFallbackUrl.c_str(), s_cloudUser.c_str());
}

void modemGetCloudConfig(char* url, int urlN, char* user, int userN) {
  portENTER_CRITICAL(&s_snapMux);
  if (url && urlN > 0) { strncpy(url, s_cloudUrl.c_str(), urlN - 1); url[urlN - 1] = 0; }
  if (user && userN > 0) { strncpy(user, s_cloudUser.c_str(), userN - 1); user[userN - 1] = 0; }
  portEXIT_CRITICAL(&s_snapMux);
}

void modemEnqueueTarget(const RidTarget* t) {
  if (!t || !s_uploadQ || !t->id[0]) return;
  UploadItem item;
  memset(&item, 0, sizeof(item));
  strncpy(item.uaId, t->id, 20);
  item.uaType = t->uaType;
  item.lat = t->lat;
  item.lon = t->lon;
  item.alt = t->alt;
  item.spd = t->spd;
  item.rssi = (int)t->rssi;
  item.deviceTsSec = clockValid() ? (clockNowMs() / 1000ULL) : (millis() / 1000ULL);
  if (xQueueSend(s_uploadQ, &item, 0) != pdTRUE) {
    UploadItem drop;
    xQueueReceive(s_uploadQ, &drop, 0);
    xQueueSend(s_uploadQ, &item, 0);
  }
}

// ================= AT 指令与 HTTP 工具 =================
static String sendATWait(const char* cmd, const char* waitFor, uint32_t timeoutMs) {
  while (Modem.available()) Modem.read();
  if (cmd && cmd[0]) {
    Modem.print(cmd);
    Modem.print("\r\n");
  }
  String resp;
  resp.reserve(256);
  uint32_t t0 = millis();
  while (millis() - t0 < timeoutMs) {
    while (Modem.available()) {
      resp += (char)Modem.read();
    }
    if (waitFor && resp.indexOf(waitFor) >= 0) {
      vTaskDelay(pdMS_TO_TICKS(15));
      while (Modem.available()) resp += (char)Modem.read();
      break;
    }
    if (resp.indexOf("ERROR") >= 0 || resp.indexOf("+CME ERROR") >= 0) {
      vTaskDelay(pdMS_TO_TICKS(15));
      while (Modem.available()) resp += (char)Modem.read();
      break;
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
  return resp;
}

static bool probeBaud(ModemSnapshot& st) {
  const uint32_t bauds[] = {115200, 9600};
  for (uint32_t b : bauds) {
    Modem.end();
    vTaskDelay(pdMS_TO_TICKS(50));
    Modem.begin(b, SERIAL_8N1, M800_RX_PIN, M800_TX_PIN);
    vTaskDelay(pdMS_TO_TICKS(100));
    for (int i = 0; i < 2; i++) {
      String r = sendATWait("AT", "OK", 400);
      if (r.indexOf("OK") >= 0) {
        st.uartOk = true;
        st.baud = b;
        sendATWait("ATE0", "OK", 400);
        Serial.printf("[4G] M800ZG 串口握手成功 baud=%u\n", b);
        return true;
      }
    }
  }
  st.uartOk = false;
  return false;
}

static int csqToBars(int csq) {
  if (csq >= 99 || csq < 2) return 0;
  if (csq >= 20) return 4;
  if (csq >= 14) return 3;
  if (csq >= 8) return 2;
  return 1;
}

// 从 GPS UTC(HHMMSS.sss) + Date(DDMMYY) 同步系统时钟(仅未校时或首次定位调用)
static void syncClockFromGps(const String& utcStr, const String& dateStr) {
  if (utcStr.length() < 6 || dateStr.length() < 6) return;
  int hh = utcStr.substring(0, 2).toInt();
  int mm = utcStr.substring(2, 4).toInt();
  int ss = utcStr.substring(4, 6).toInt();
  int day = dateStr.substring(0, 2).toInt();
  int mon = dateStr.substring(2, 4).toInt();
  int yr = 2000 + dateStr.substring(4, 6).toInt();
  if (yr < 2024 || mon < 1 || mon > 12 || day < 1 || day > 31) return;

  // Howard Hinnant civil-to-days 算法转为 Unix 天数
  int y = yr - (mon <= 2);
  int era = (y >= 0 ? y : y - 399) / 400;
  unsigned yoe = (unsigned)(y - era * 400);
  unsigned doy = (153 * (mon + (mon > 2 ? -3 : 9)) + 2) / 5 + day - 1;
  unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  long long days = era * 146097LL + (long long)doe - 719468LL;
  uint64_t unixSec = (uint64_t)(days * 86400LL + hh * 3600LL + mm * 60LL + ss);
  if (unixSec > 1700000000ULL) {
    clockSet(unixSec * 1000ULL);
  }
}

static void parseUrlHostPath(const String& fullUrl, String& outHost, String& outPathPrefix) {
  int schemeEnd = fullUrl.indexOf("://");
  int hostStart = (schemeEnd >= 0) ? (schemeEnd + 3) : 0;
  int pathStart = fullUrl.indexOf('/', hostStart);
  if (pathStart < 0) {
    outHost = fullUrl.substring(hostStart);
    outPathPrefix = "";
  } else {
    outHost = fullUrl.substring(hostStart, pathStart);
    outPathPrefix = fullUrl.substring(pathStart);
    if (outPathPrefix.endsWith("/")) outPathPrefix.remove(outPathPrefix.length() - 1);
  }
}

static bool extractJsonString(const String& json, const char* key, String& outVal) {
  String pat = String("\"") + key + "\":\"";
  int idx = json.indexOf(pat);
  if (idx < 0) return false;
  int start = idx + pat.length();
  int end = json.indexOf('"', start);
  if (end < 0) return false;
  outVal = json.substring(start, end);
  return true;
}

static bool ensureHttpPdpReady(ModemSnapshot& st, bool& sslInited) {
  String r = sendATWait("AT+QIACT?", "OK", 1000);
  if (r.indexOf("+QIACT: 1,1") < 0) {
    sendATWait("AT+QICSGP=1,1,\"\",\"\",\"\",1", "OK", 1500);
    r = sendATWait("AT+QIACT=1", "OK", 15000);
    if (r.indexOf("OK") < 0) {
      st.pdpOk = false;
      snprintf(st.lastErr, sizeof(st.lastErr), "PDP激活失败");
      return false;
    }
  }
  st.pdpOk = true;
  if (!sslInited) {
    sendATWait("AT+QHTTPCFG=\"contextid\",1", "OK", 600);
    sendATWait("AT+QHTTPCFG=\"responseheader\",0", "OK", 600);
    sendATWait("AT+QHTTPCFG=\"requestheader\",1", "OK", 600);
    sendATWait("AT+QSSLCFG=\"sslversion\",1,4", "OK", 600);
    sendATWait("AT+QSSLCFG=\"ciphersuite\",1,0xFFFF", "OK", 600);
    sendATWait("AT+QSSLCFG=\"seclevel\",1,0", "OK", 600);
    sendATWait("AT+QHTTPCFG=\"sslctxid\",1", "OK", 600);
    sslInited = true;
  }
  return true;
}

static bool m800HttpPostJson(
    const String& baseUrl,
    const String& apiSubPath,
    const String& bodyJson,
    const String& token,
    int& outHttpStatus,
    String& outRespBody) {
  outHttpStatus = -1;
  outRespBody = "";

  String host, prefix;
  parseUrlHostPath(baseUrl, host, prefix);
  String fullUrl = baseUrl;
  if (fullUrl.endsWith("/")) fullUrl.remove(fullUrl.length() - 1);
  fullUrl += apiSubPath;
  String reqPath = prefix + apiSubPath;

  // 1. 下发目标 URL
  char urlCmd[64];
  snprintf(urlCmd, sizeof(urlCmd), "AT+QHTTPURL=%u,15", (unsigned)fullUrl.length());
  String r = sendATWait(urlCmd, "CONNECT", 2000);
  if (r.indexOf("CONNECT") < 0) return false;
  Modem.print(fullUrl);
  r = sendATWait(nullptr, "OK", 2000);
  if (r.indexOf("OK") < 0) return false;

  // 2. 组装完整 HTTP/1.1 POST 报文(requestheader=1 模式)
  String req;
  req.reserve(bodyJson.length() + 260);
  req += "POST "; req += reqPath; req += " HTTP/1.1\r\n";
  req += "Host: "; req += host; req += "\r\n";
  req += "Content-Type: application/json\r\n";
  if (token.length() > 0) {
    req += "x-token: "; req += token; req += "\r\n";
  }
  req += "Content-Length: "; req += String(bodyJson.length()); req += "\r\n";
  req += "Connection: close\r\n\r\n";
  req += bodyJson;

  char postCmd[64];
  snprintf(postCmd, sizeof(postCmd), "AT+QHTTPPOST=%u,25,25", (unsigned)req.length());
  r = sendATWait(postCmd, "CONNECT", 3000);
  if (r.indexOf("CONNECT") < 0) return false;

  // 发送完整 HTTP 请求字节
  const uint8_t* ptr = (const uint8_t*)req.c_str();
  size_t rem = req.length();
  while (rem > 0) {
    size_t chunk = rem > 512 ? 512 : rem;
    Modem.write(ptr, chunk);
    ptr += chunk;
    rem -= chunk;
    vTaskDelay(pdMS_TO_TICKS(5));
  }

  // 等待 OK 及异步结果 +QHTTPPOST: <err>,<status>,<len>
  String postRes;
  uint32_t t0 = millis();
  while (millis() - t0 < 15000) {
    while (Modem.available()) postRes += (char)Modem.read();
    int qp = postRes.indexOf("+QHTTPPOST:");
    if (qp >= 0) {
      int nl = postRes.indexOf('\n', qp);
      if (nl > qp) {
        String line = postRes.substring(qp + 11, nl);
        line.trim();
        int c1 = line.indexOf(',');
        int c2 = (c1 >= 0) ? line.indexOf(',', c1 + 1) : -1;
        int err = (c1 >= 0) ? line.substring(0, c1).toInt() : line.toInt();
        if (err == 0 && c1 >= 0) {
          outHttpStatus = (c2 > c1)
            ? line.substring(c1 + 1, c2).toInt()
            : line.substring(c1 + 1).toInt();
        }
        break;
      }
    }
    if (postRes.indexOf("ERROR") >= 0) break;
    vTaskDelay(pdMS_TO_TICKS(20));
  }
  if (outHttpStatus <= 0) return false;

  // 3. 读取响应体
  String rd = sendATWait("AT+QHTTPREAD=10", "+QHTTPREAD:", 5000);
  int cs = rd.indexOf("CONNECT");
  if (cs >= 0) {
    cs += 7;
    while (cs < (int)rd.length() && (rd[cs] == '\r' || rd[cs] == '\n')) cs++;
    int ce = rd.indexOf("\r\nOK", cs);
    if (ce < 0) ce = rd.indexOf("\nOK", cs);
    if (ce < 0) ce = rd.indexOf("+QHTTPREAD:", cs);
    if (ce > cs) {
      outRespBody = rd.substring(cs, ce);
      outRespBody.trim();
    }
  }
  return true;
}

static bool m800HttpGetStatus(const String& baseUrl, const String& apiSubPath, int& outHttpStatus) {
  outHttpStatus = -1;
  String host, prefix;
  parseUrlHostPath(baseUrl, host, prefix);
  String fullUrl = baseUrl;
  if (fullUrl.endsWith("/")) fullUrl.remove(fullUrl.length() - 1);
  fullUrl += apiSubPath;
  String reqPath = prefix + apiSubPath;

  char urlCmd[64];
  snprintf(urlCmd, sizeof(urlCmd), "AT+QHTTPURL=%u,10", (unsigned)fullUrl.length());
  String r = sendATWait(urlCmd, "CONNECT", 1500);
  if (r.indexOf("CONNECT") < 0) return false;
  Modem.print(fullUrl);
  r = sendATWait(nullptr, "OK", 1500);
  if (r.indexOf("OK") < 0) return false;

  String req = "GET " + reqPath + " HTTP/1.1\r\nHost: " + host + "\r\nConnection: close\r\n\r\n";
  // requestheader=1 下使用 QHTTPGET=timeout,wait_connect? EG800Z 使用 QHTTPPOST 或暂切 requestheader=0 做 GET
  sendATWait("AT+QHTTPCFG=\"requestheader\",0", "OK", 500);
  r = sendATWait("AT+QHTTPGET=8", "+QHTTPGET:", 9000);
  sendATWait("AT+QHTTPCFG=\"requestheader\",1", "OK", 500);

  int qg = r.indexOf("+QHTTPGET:");
  if (qg >= 0) {
    int nl = r.indexOf('\n', qg);
    String line = (nl > qg) ? r.substring(qg + 10, nl) : r.substring(qg + 10);
    line.trim();
    int c1 = line.indexOf(',');
    int c2 = (c1 >= 0) ? line.indexOf(',', c1 + 1) : -1;
    int err = (c1 >= 0) ? line.substring(0, c1).toInt() : line.toInt();
    if (err == 0 && c1 >= 0) {
      outHttpStatus = (c2 > c1) ? line.substring(c1 + 1, c2).toInt() : line.substring(c1 + 1).toInt();
      sendATWait("AT+QHTTPREAD=3", "OK", 1500);
      return outHttpStatus > 0;
    }
  }
  return false;
}

static bool cloudLogin(ModemSnapshot& st, int slotIdx, const String& url, const String& user, const String& pass, String& token) {
  if (url.isEmpty() || user.isEmpty() || pass.isEmpty()) {
    st.cloudConfigured = false;
    st.cloudLoggedIn = false;
    return false;
  }
  st.cloudConfigured = true;

  String body = String("{\"username\":\"") + user + "\",\"password\":\"" + pass + "\",\"client_type\":\"mp\"}";
  int status = -1;
  String resp;
  if (!m800HttpPostJson(url, "/auth/login", body, "", status, resp)) {
    snprintf(st.lastErr, sizeof(st.lastErr), "%s登录超时", slotIdx == 0 ? "主" : "备");
    st.cloudLoggedIn = false;
    return false;
  }
  if (status == 200 && extractJsonString(resp, "token", token) && token.length() > 16) {
    Preferences p;
    p.begin("cloud", false);
    p.putString(slotIdx == 0 ? "token0" : "token1", token);
    p.end();
    st.cloudLoggedIn = true;
    st.lastErr[0] = 0;
    Serial.printf("[4G] %s节点登录成功 (%s)\n", slotIdx == 0 ? "主用CloudBase" : "备用GCP", url.c_str());
    return true;
  }
  st.cloudLoggedIn = false;
  snprintf(st.lastErr, sizeof(st.lastErr), "%s登录失败%d", slotIdx == 0 ? "主" : "备", status);
  Serial.printf("[4G] %s登录失败 HTTP=%d body=%s\n", slotIdx == 0 ? "主用" : "备用", status, resp.c_str());
  return false;
}

// ================= 主后台任务 =================
static void modemTask(void* arg) {
  ModemSnapshot st = {};
  bool sslInited = false;
  uint32_t lastNetMs = 0;
  uint32_t lastGpsMs = 0;
  uint32_t lastHbMs = 0;
  uint32_t lastUploadMs = 0;
  uint32_t lastProbeMs = 0;
  double lastHbLat = 0.0, lastHbLon = 0.0;
  int failStreak = 0;
  int activeSlot = 0;          // 0 = 主用 CloudBase, 1 = 备用 GCP (<YOUR_GCP_SERVER_IP>)
  int slotErrCount[2] = {0, 0};

  vTaskDelay(pdMS_TO_TICKS(1200));

  for (;;) {
    String primaryUrl, fallbackUrl, user, pass, tok0, tok1;
    portENTER_CRITICAL(&s_snapMux);
    primaryUrl = s_cloudUrl;
    fallbackUrl = s_cloudFallbackUrl;
    user = s_cloudUser;
    pass = s_cloudPass;
    tok0 = s_cloudTokens[0];
    tok1 = s_cloudTokens[1];
    bool dirty = s_cfgDirty;
    s_cfgDirty = false;
    portEXIT_CRITICAL(&s_snapMux);

    if (dirty) {
      sslInited = false;
      activeSlot = 0;
      slotErrCount[0] = 0;
      slotErrCount[1] = 0;
      st.usingFallback = false;
      st.cloudLoggedIn = !tok0.isEmpty();
    }
    st.cloudConfigured = (!primaryUrl.isEmpty() && !user.isEmpty() && !pass.isEmpty());
    const String& activeUrl = (activeSlot == 1 && !fallbackUrl.isEmpty()) ? fallbackUrl : primaryUrl;
    String& token = (activeSlot == 1 && !fallbackUrl.isEmpty()) ? tok1 : tok0;
    st.usingFallback = (activeSlot == 1 && !fallbackUrl.isEmpty());

    uint32_t now = millis();

  // 1. 确保串口握手 (V2 支持连续失败 3 轮后硬复位 M800ZG)
    if (!st.uartOk) {
      probeBaud(st);
      updateSnap(st);
      if (!st.uartOk) {
#ifdef RID_HW_V2
        static int s_probeFails = 0;
        if (++s_probeFails >= 3) {
          s_probeFails = 0;
          Serial.println("[4G] 串口握手连续失败，脉冲复位 M800ZG...");
          pinMode(M800_RST_PIN, OUTPUT);
          digitalWrite(M800_RST_PIN, LOW);
          vTaskDelay(pdMS_TO_TICKS(250));
          pinMode(M800_RST_PIN, INPUT);   // 释放高阻，由模组内部上拉
          vTaskDelay(pdMS_TO_TICKS(2500));
        }
#endif
        vTaskDelay(pdMS_TO_TICKS(3000));
        continue;
      }
    }

    // 2. 周期检查 SIM / CSQ / 4G 注册
    if (now - lastNetMs >= 5000 || !st.netReg) {
      lastNetMs = now;
      String r = sendATWait("AT+CPIN?", "OK", 500);
      if (r.isEmpty()) {
        failStreak++;
        if (failStreak >= 4) { st.uartOk = false; failStreak = 0; }
        updateSnap(st);
        vTaskDelay(pdMS_TO_TICKS(1000));
        continue;
      }
      failStreak = 0;
      st.simReady = (r.indexOf("READY") >= 0);

      r = sendATWait("AT+CSQ", "OK", 500);
      int p = r.indexOf("+CSQ:");
      if (p >= 0) {
        int c1 = r.indexOf(',', p);
        if (c1 > p) {
          st.csq = r.substring(p + 5, c1).toInt();
          st.bars4g = csqToBars(st.csq);
        }
      }

      r = sendATWait("AT+CEREG?", "OK", 500);
      st.netReg = (r.indexOf(",1") >= 0 || r.indexOf(",5") >= 0);
      updateSnap(st);
    }

    // 3. GPS 开启与坐标轮询
    if (now - lastGpsMs >= GPS_POLL_MS) {
      lastGpsMs = now;
      if (!st.gpsOn) {
        String r = sendATWait("AT+QGPS=1", "OK", 700);
        if (r.indexOf("OK") >= 0 || r.indexOf("504") >= 0 || r.indexOf("516") >= 0) {
          st.gpsOn = true;
        }
      }
      if (st.gpsOn) {
        String r = sendATWait("AT+QGPSLOC=2", "OK", 800);
        int gp = r.indexOf("+QGPSLOC:");
        if (gp >= 0) {
          String line = r.substring(gp + 9);
          int nl = line.indexOf('\n');
          if (nl > 0) line = line.substring(0, nl);
          line.trim();
          String parts[12];
          int idx = 0, start = 0;
          for (int i = 0; i <= (int)line.length() && idx < 12; i++) {
            if (i == (int)line.length() || line[i] == ',') {
              parts[idx++] = line.substring(start, i);
              start = i + 1;
            }
          }
          if (idx >= 3) {
            double lat = parts[1].toDouble();
            double lon = parts[2].toDouble();
            if (fabs(lat) > 0.001 || fabs(lon) > 0.001) {
              bool firstFix = !st.gpsFixed;
              st.gpsFixed = true;
              st.gpsLatWgs84 = lat;
              st.gpsLonWgs84 = lon;
              if (idx >= 11) st.gpsSats = parts[10].toInt();
              if (!clockValid() && idx >= 10) {
                syncClockFromGps(parts[0], parts[9]);
              }
              if (firstFix || (fabs(lastHbLat) > 0.001 && haversineM(lastHbLat, lastHbLon, lat, lon) >= GPS_MOVE_TRIGGER_M)) {
                lastHbMs = 0; // 触发立即位置心跳
              }
            }
          }
        } else {
          st.gpsFixed = false;
        }
      }
      updateSnap(st);
    }

    // 4. 云端连接 / 双云主备切换 / 登录 / 心跳 / 批量上报
    if (st.simReady && st.netReg && st.cloudConfigured) {
      if (!st.pdpOk) ensureHttpPdpReady(st, sslInited);
      if (st.pdpOk) {
        // 若当前在备用节点，每隔 CLOUD_PROBE_BACK_MS 探测一次主用 CloudBase 是否恢复
        if (activeSlot == 1 && !primaryUrl.isEmpty() && (now - lastProbeMs >= CLOUD_PROBE_BACK_MS)) {
          lastProbeMs = now;
          int probeStatus = -1;
          if (m800HttpGetStatus(primaryUrl, "/health", probeStatus) && probeStatus == 200) {
            Serial.println("[4G] 主用 CloudBase 已恢复，切回主用节点");
            activeSlot = 0;
            slotErrCount[0] = 0;
            st.usingFallback = false;
            lastHbMs = 0; // 立即往主用补发一次心跳上线
            updateSnap(st);
            continue;
          }
        }

        if (token.isEmpty()) {
          if (cloudLogin(st, activeSlot, activeUrl, user, pass, token)) {
            slotErrCount[activeSlot] = 0;
            portENTER_CRITICAL(&s_snapMux);
            s_cloudTokens[activeSlot] = token;
            portEXIT_CRITICAL(&s_snapMux);
          } else {
            slotErrCount[activeSlot]++;
            if (activeSlot == 0 && !fallbackUrl.isEmpty() && slotErrCount[0] >= CLOUD_FAILOVER_THRESHOLD) {
              Serial.println("[4G] 主用 CloudBase 不可达，自动切入备用 GCP (<YOUR_GCP_SERVER_IP>)");
              activeSlot = 1;
              slotErrCount[1] = 0;
              lastProbeMs = now;
              lastHbMs = 0;
              st.usingFallback = true;
            } else if (activeSlot == 1 && slotErrCount[1] >= CLOUD_FAILOVER_THRESHOLD) {
              activeSlot = 0;
              slotErrCount[0] = 0;
              st.usingFallback = false;
            }
          }
          updateSnap(st);
        }

        if (!token.isEmpty()) {
          char sn[SN_LEN + 1];
          snGet(sn, sizeof(sn));
          bool switchedNow = false;

          // 4a. 心跳上传 (60s 或位置变化>25m)
          if (lastHbMs == 0 || (now - lastHbMs >= CLOUD_HEARTBEAT_MS)) {
            lastHbMs = now;
            int batPct = batteryPercent(batteryVoltageMv());
            if (batPct < 0) batPct = 100; // USB 供电视为满电
            String hb = "{";
            if (st.gpsFixed) {
              double gLat, gLon;
              coordWgs84ToGcj02(st.gpsLatWgs84, st.gpsLonWgs84, &gLat, &gLon);
              char buf[160];
              snprintf(buf, sizeof(buf),
                "\"lat\":%.6f,\"lon\":%.6f,\"lat_wgs84\":%.6f,\"lon_wgs84\":%.6f,",
                gLat, gLon, st.gpsLatWgs84, st.gpsLonWgs84);
              hb += buf;
              lastHbLat = st.gpsLatWgs84;
              lastHbLon = st.gpsLonWgs84;
            }
            hb += "\"battery\":" + String(batPct) + "}";

            int httpStatus = -1;
            String resp;
            String hbPath = String("/devices/") + sn + "/heartbeat";
            if (m800HttpPostJson(activeUrl, hbPath, hb, token, httpStatus, resp)) {
              if (httpStatus == 401 || resp.indexOf("10401") >= 0) {
                token = "";
                portENTER_CRITICAL(&s_snapMux); s_cloudTokens[activeSlot] = ""; portEXIT_CRITICAL(&s_snapMux);
                st.cloudLoggedIn = false;
              } else if (httpStatus == 200) {
                slotErrCount[activeSlot] = 0;
                st.cloudLoggedIn = true;
                st.lastErr[0] = 0;
              } else {
                snprintf(st.lastErr, sizeof(st.lastErr), "心跳错误 %d", httpStatus);
                if (httpStatus >= 500 || httpStatus == 429) slotErrCount[activeSlot]++;
              }
            } else {
              st.pdpOk = false;
              slotErrCount[activeSlot]++;
              snprintf(st.lastErr, sizeof(st.lastErr), "心跳超时");
            }

            if (activeSlot == 0 && !fallbackUrl.isEmpty() && slotErrCount[0] >= CLOUD_FAILOVER_THRESHOLD) {
              Serial.println("[4G] 主用心跳连续异常，自动切入备用 GCP");
              activeSlot = 1;
              slotErrCount[1] = 0;
              lastProbeMs = now;
              lastHbMs = 0;
              st.usingFallback = true;
              switchedNow = true;
            } else if (activeSlot == 1 && slotErrCount[1] >= CLOUD_FAILOVER_THRESHOLD) {
              activeSlot = 0;
              slotErrCount[0] = 0;
              lastHbMs = 0;
              st.usingFallback = false;
              switchedNow = true;
            }
            updateSnap(st);
          }

          // 4b. 批量上报 RID 侦测记录 (每 5 秒且队列非空)
          if (!switchedNow && now - lastUploadMs >= CLOUD_UPLOAD_MS && uxQueueMessagesWaiting(s_uploadQ) > 0) {
            lastUploadMs = now;
            // 按 ua_id 去重保留最新一条
            UploadItem items[12];
            int count = 0;
            UploadItem tmp;
            while (xQueueReceive(s_uploadQ, &tmp, 0) == pdTRUE) {
              int found = -1;
              for (int i = 0; i < count; i++) {
                if (strcmp(items[i].uaId, tmp.uaId) == 0) { found = i; break; }
              }
              if (found >= 0) items[found] = tmp;
              else if (count < 12) items[count++] = tmp;
            }
            if (count > 0) {
              s_batchSeq++;
              uint64_t tsBatch = clockValid() ? (clockNowMs() / 1000ULL) : (millis() / 1000ULL);
              String payload;
              payload.reserve(256 + count * 160);
              char hdr[192];
              snprintf(hdr, sizeof(hdr),
                "{\"detector_sn\":\"%s\",\"model\":\"%s\",\"fw_version\":\"%s%s\",\"batch_id\":\"%s_%llu_%u\",\"records\":[",
                sn, FW_MODEL_ID, FW_VERSION, FW_BUILD_TAG, sn, (unsigned long long)tsBatch, (unsigned)s_batchSeq);
              payload += hdr;
              for (int i = 0; i < count; i++) {
                double gLat = 0.0, gLon = 0.0;
                coordWgs84ToGcj02(items[i].lat, items[i].lon, &gLat, &gLon);
                char rec[200];
                snprintf(rec, sizeof(rec),
                  "%s{\"ua_id\":\"%s\",\"ua_type\":%d,\"lat\":%.6f,\"lon\":%.6f,"
                  "\"lat_wgs84\":%.6f,\"lon_wgs84\":%.6f,\"alt\":%.1f,\"speed\":%.1f,\"rssi\":%d,\"device_ts\":%llu}",
                  (i > 0 ? "," : ""), items[i].uaId, items[i].uaType,
                  gLat, gLon, items[i].lat, items[i].lon,
                  items[i].alt, items[i].spd, items[i].rssi,
                  (unsigned long long)items[i].deviceTsSec);
                payload += rec;
              }
              payload += "]}";

              int httpStatus = -1;
              String resp;
              if (m800HttpPostJson(activeUrl, "/rid/upload", payload, token, httpStatus, resp)) {
                if (httpStatus == 401 || resp.indexOf("10401") >= 0) {
                  token = "";
                  portENTER_CRITICAL(&s_snapMux); s_cloudTokens[activeSlot] = ""; portEXIT_CRITICAL(&s_snapMux);
                  st.cloudLoggedIn = false;
                } else if (httpStatus == 200) {
                  slotErrCount[activeSlot] = 0;
                  st.cloudLoggedIn = true;
                  st.lastUploadOkMs = millis();
                  st.uploadCount += (uint32_t)count;
                  st.lastErr[0] = 0;
                  Serial.printf("[4G] 已上报 %d 条 RID 记录到 %s\n", count, activeSlot == 0 ? "CloudBase" : "GCP");
                } else {
                  snprintf(st.lastErr, sizeof(st.lastErr), "上报失败 %d", httpStatus);
                  if (httpStatus >= 500 || httpStatus == 429) slotErrCount[activeSlot]++;
                  Serial.printf("[4G] 上报失败 HTTP=%d body=%s\n", httpStatus, resp.c_str());
                }
              } else {
                st.pdpOk = false;
                slotErrCount[activeSlot]++;
                snprintf(st.lastErr, sizeof(st.lastErr), "上报超时");
              }

              if (activeSlot == 0 && !fallbackUrl.isEmpty() && slotErrCount[0] >= CLOUD_FAILOVER_THRESHOLD) {
                Serial.println("[4G] 主用上报连续失败，自动切入备用 GCP");
                activeSlot = 1;
                slotErrCount[1] = 0;
                lastProbeMs = now;
                lastHbMs = 0;
                st.usingFallback = true;
              } else if (activeSlot == 1 && slotErrCount[1] >= CLOUD_FAILOVER_THRESHOLD) {
                activeSlot = 0;
                slotErrCount[0] = 0;
                lastHbMs = 0;
                st.usingFallback = false;
              }
              updateSnap(st);
            }
          }
        }
      }
    }

    vTaskDelay(pdMS_TO_TICKS(250));
  }
}

void modemInit() {
#ifdef RID_HW_V2
  // 释放 M800_RST (GPIO16) 为高阻输入, 防止上电误拉低复位脚
  pinMode(M800_RST_PIN, INPUT);
#endif
  Preferences p;
  p.begin("cloud", true);
  String u = p.getString("url", "");
  String u2 = p.getString("url2", "");
  String usr = p.getString("user", "");
  String pwd = p.getString("pass", "");
  String tok0 = p.getString("token0", p.getString("token", ""));
  String tok1 = p.getString("token1", "");
  p.end();

  if (!u.isEmpty()) s_cloudUrl = u;
  if (!u2.isEmpty()) s_cloudFallbackUrl = u2;
  if (!usr.isEmpty()) s_cloudUser = usr;
  if (!pwd.isEmpty()) s_cloudPass = pwd;
  if (!tok0.isEmpty()) s_cloudTokens[0] = tok0;
  if (!tok1.isEmpty()) s_cloudTokens[1] = tok1;

  s_uploadQ = xQueueCreate(16, sizeof(UploadItem));
  xTaskCreatePinnedToCore(modemTask, "m800_4g", 8192, nullptr, 1, nullptr, 0);
  Serial.printf("[4G] M800ZG 后台任务已启动 (主=%s, 备=%s)\n",
    s_cloudUrl.c_str(), s_cloudFallbackUrl.c_str());
}

#else
void modemInit() {}
void modemEnqueueTarget(const RidTarget* t) {}
void modemGetSnapshot(ModemSnapshot* out) { if (out) memset(out, 0, sizeof(ModemSnapshot)); }
void modemSetCloudConfig(const char* url, const char* user, const char* pass, const char* fallbackUrl) {}
void modemGetCloudConfig(char* url, int urlN, char* user, int userN) {
  if (url && urlN > 0) url[0] = 0;
  if (user && userN > 0) user[0] = 0;
}
#endif
