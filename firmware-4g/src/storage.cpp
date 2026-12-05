// storage.cpp - 侦测记录持久化(LittleFS) + 历史下发
#include "storage.h"
#include "rid_targets.h"
#include "pmc_db.h"
#include "clock.h"
#include <Arduino.h>
#include <LittleFS.h>
#include <math.h>

#define REC_FILE "/rid_records.jsonl"
#define FLIGHT_GAP_MS (10 * 60 * 1000)   // 同机两次信号间隔 >10min → 新架次

// 单条架次记录(内存态; 部分字段写文件, lastSeenMs 仅内存用)
struct RidRecord {
  char    mac[18];
  char    id[21];
  char    model[24];      // PMC 查表机型(UTF-8), 空=未收录
  int     uaType;
  int16_t rssi;
  float   lat, lon, alt, spd;
  float   opLat, opLon;
  int16_t maxAlt;
  float   dist;           // 飞行距离(米, 位置变化 ≥2m 才累加, 过滤定位抖动)
  uint32_t firstSeen;     // Unix 秒(校时后), 0=未校时
  uint32_t lastSeen;      // Unix 秒
  uint32_t lastSeenMs;    // 内存: 最后一次更新(与 nowMs() 同源), 架次间隔判断用
  char    src[6];         // "wifi"/"ble"
};

static RidRecord s_recs[STORAGE_MAX_RECORDS];
static int  s_recCount = 0;
static bool s_dirty = false;
static int  s_histIdx = 0;

// 当前时间(毫秒): 校时后用 Unix 毫秒, 否则用 uptime(保证架次间隔判断同源)
static uint32_t nowMs() {
  return clockValid() ? (uint32_t)clockNowMs() : millis();
}
// Unix 秒(校时后), 0=未校时
static uint32_t nowUnixSec() {
  uint64_t ms = clockNowMs();
  return ms ? (uint32_t)(ms / 1000) : 0;
}

// 两点球面距离(米)
static float haversineM(float lat1, float lon1, float lat2, float lon2) {
  const float R = 6371000.0f;
  float dLat = (lat2 - lat1) * 0.0174532925f;
  float dLon = (lon2 - lon1) * 0.0174532925f;
  float a = sinf(dLat / 2) * sinf(dLat / 2) +
            cosf(lat1 * 0.0174532925f) * cosf(lat2 * 0.0174532925f) *
            sinf(dLon / 2) * sinf(dLon / 2);
  return R * 2 * atan2f(sqrtf(a), sqrtf(1.0f - a));
}

// 序列化一行 JSON(固定字段顺序, 便于 sscanf 读回)
// withKey=true 用于 BLE 下发(小程序按 key 去重合并); 写文件不用 key(loadFile 的 sscanf 无 key 字段)
static int recToJson(const RidRecord& r, char* buf, size_t n, bool withKey) {
  char latS[16], lonS[16], opLatS[16], opLonS[16], altS[10], spdS[10], distS[10];
  dtostrf(r.lat, 1, 6, latS);
  dtostrf(r.lon, 1, 6, lonS);
  dtostrf(r.opLat, 1, 6, opLatS);
  dtostrf(r.opLon, 1, 6, opLonS);
  dtostrf(r.alt, 1, 1, altS);
  dtostrf(r.spd, 1, 1, spdS);
  dtostrf(r.dist, 1, 1, distS);
  if (withKey) {
    return snprintf(buf, n,
      "{\"t\":\"r\",\"key\":\"%s_%lu\",\"mac\":\"%s\",\"id\":\"%s\",\"model\":\"%s\",\"ua_type\":%d,\"rssi\":%d,"
      "\"max_alt\":%d,\"first\":%lu,\"last\":%lu,"
      "\"lat\":%s,\"lon\":%s,\"op_lat\":%s,\"op_lon\":%s,\"alt\":%s,\"spd\":%s,\"src\":\"%s\",\"dist\":%s}",
      r.mac, (unsigned long)r.firstSeen, r.mac, r.id, r.model, r.uaType, (int)r.rssi, (int)r.maxAlt,
      (unsigned long)r.firstSeen, (unsigned long)r.lastSeen,
      latS, lonS, opLatS, opLonS, altS, spdS, r.src, distS);
  }
  return snprintf(buf, n,
    "{\"t\":\"r\",\"mac\":\"%s\",\"id\":\"%s\",\"model\":\"%s\",\"ua_type\":%d,\"rssi\":%d,"
    "\"max_alt\":%d,\"first\":%lu,\"last\":%lu,"
    "\"lat\":%s,\"lon\":%s,\"op_lat\":%s,\"op_lon\":%s,\"alt\":%s,\"spd\":%s,\"src\":\"%s\",\"dist\":%s}",
    r.mac, r.id, r.model, r.uaType, (int)r.rssi, (int)r.maxAlt,
    (unsigned long)r.firstSeen, (unsigned long)r.lastSeen,
    latS, lonS, opLatS, opLonS, altS, spdS, r.src, distS);
}

static void saveFile() {
  File f = LittleFS.open(REC_FILE, "w");
  if (!f) { Serial.println("[storage] 打开文件失败"); return; }
  for (int i = 0; i < s_recCount; i++) {
    char line[320];
    int n = recToJson(s_recs[i], line, sizeof(line), false);   // 写文件不带 key
    if (n > 0) f.println(line);
  }
  f.close();
  s_dirty = false;
  Serial.printf("[storage] 已落盘 %d 条记录\n", s_recCount);
}

static void loadFile() {
  if (!LittleFS.exists(REC_FILE)) return;
  File f = LittleFS.open(REC_FILE, "r");
  if (!f) return;
  s_recCount = 0;
  char line[320];
  while (f.available() && s_recCount < STORAGE_MAX_RECORDS) {
    int len = f.readBytesUntil('\n', line, sizeof(line) - 1);
    line[len] = 0;
    if (len < 15) continue;
    RidRecord r;
    memset(&r, 0, sizeof(r));
    int uaType = 0, rssi = 0, maxAlt = 0;
    unsigned long first = 0, last = 0;
    float dist = 0;
    // 新格式(含 dist, 行尾): {"t":"r",...,"src":"xx","dist":123.4}
    int got = sscanf(line,
      "{\"t\":\"r\",\"mac\":\"%17[^\"]\",\"id\":\"%20[^\"]\",\"model\":\"%23[^\"]\",\"ua_type\":%d,\"rssi\":%d,"
      "\"max_alt\":%d,\"first\":%lu,\"last\":%lu,"
      "\"lat\":%f,\"lon\":%f,\"op_lat\":%f,\"op_lon\":%f,\"alt\":%f,\"spd\":%f,\"src\":\"%5[^\"]\",\"dist\":%f}",
      r.mac, r.id, r.model, &uaType, &rssi, &maxAlt, &first, &last,
      &r.lat, &r.lon, &r.opLat, &r.opLon, &r.alt, &r.spd, r.src, &dist);
    if (got < 16) {
      // 旧格式(无 dist): 兼容升级前写入的文件
      memset(&r, 0, sizeof(r));
      uaType = rssi = maxAlt = 0; first = last = 0;
      got = sscanf(line,
        "{\"t\":\"r\",\"mac\":\"%17[^\"]\",\"id\":\"%20[^\"]\",\"model\":\"%23[^\"]\",\"ua_type\":%d,\"rssi\":%d,"
        "\"max_alt\":%d,\"first\":%lu,\"last\":%lu,"
        "\"lat\":%f,\"lon\":%f,\"op_lat\":%f,\"op_lon\":%f,\"alt\":%f,\"spd\":%f,\"src\":\"%5[^\"]\"}",
        r.mac, r.id, r.model, &uaType, &rssi, &maxAlt, &first, &last,
        &r.lat, &r.lon, &r.opLat, &r.opLon, &r.alt, &r.spd, r.src);
    }
    if (got >= 13) {
      r.uaType = uaType; r.rssi = (int16_t)rssi; r.maxAlt = (int16_t)maxAlt;
      r.dist = dist;
      r.firstSeen = (uint32_t)first;
      r.lastSeen = (uint32_t)last;
      r.lastSeenMs = r.lastSeen ? r.lastSeen * 1000 : 0;   // 重启后按 Unix 秒恢复(校时后有效)
      s_recs[s_recCount++] = r;
    }
  }
  f.close();
  Serial.printf("[storage] 已载入 %d 条历史记录\n", s_recCount);
}

void storageInit() {
  if (!LittleFS.begin()) {
    Serial.println("[storage] LittleFS 挂载失败, 尝试格式化...");
    if (LittleFS.format()) {
      if (!LittleFS.begin()) { Serial.println("[storage] 格式化后仍挂载失败"); return; }
    } else {
      Serial.println("[storage] 格式化失败"); return;
    }
  }
  Serial.printf("[storage] LittleFS 已挂载, 可用 %llu B\n",
                (unsigned long long)(LittleFS.totalBytes() - LittleFS.usedBytes()));
  loadFile();
}

// 同机最近一条架次(新记录在前)
static int findRecentByMac(const char* mac) {
  for (int i = 0; i < s_recCount; i++) {
    if (strcmp(s_recs[i].mac, mac) == 0) return i;
  }
  return -1;
}

void storageRecordUpdate(const RidTarget* t) {
  if (!t || !t->mac[0]) return;
  uint32_t now = nowMs();
  uint32_t nowUnix = nowUnixSec();
  const char* src = (t->src && t->src[0]) ? t->src : "ble";
  const char* pmc = pmcModel(t->id);
  const char* model = pmc ? pmc : "";

  int idx = findRecentByMac(t->mac);
  // 架次合并条件: 同机最近记录存在 且 时间戳有效(lastSeenMs!=0) 且 间隔 ≤10 分钟
  // 修复: lastSeenMs=0 的记录(未校时期间创建、重启后无法恢复时间)不能参与合并,
  //       否则 now - 0 会被误判为"10分钟内"→ 多架次永远叠成一个架次
  if (idx >= 0 && s_recs[idx].lastSeenMs != 0 &&
      now - s_recs[idx].lastSeenMs <= FLIGHT_GAP_MS) {
    // 同一架次: 继续更新(刷新结束时间/最大高度/最后位置/累计飞行距离)
    RidRecord& r = s_recs[idx];
    r.lastSeenMs = now;
    if (nowUnix) r.lastSeen = nowUnix;
    if (t->alt > r.maxAlt) r.maxAlt = (int16_t)t->alt;
    // 飞行距离: 位置变化 ≥2m 才累加(过滤定位抖动)
    if (r.lat != 0 || r.lon != 0) {
      float d = haversineM(r.lat, r.lon, t->lat, t->lon);
      if (d >= 2.0f) r.dist += d;
    }
    r.rssi = (int16_t)t->rssi;
    r.lat = t->lat; r.lon = t->lon;
    r.opLat = t->opLat; r.opLon = t->opLon;
    r.alt = t->alt; r.spd = t->spd;
    strncpy(r.src, src, sizeof(r.src) - 1);
    if (model[0]) strncpy(r.model, model, sizeof(r.model) - 1);
    s_dirty = true;
    return;
  }

  // 新架次(或同机间隔超时)
  if (s_recCount >= STORAGE_MAX_RECORDS) {
    memmove(s_recs, s_recs + 1, (s_recCount - 1) * sizeof(RidRecord));   // 丢最旧
    s_recCount--;
  }
  RidRecord& r = s_recs[s_recCount++];
  memset(&r, 0, sizeof(r));
  strncpy(r.mac, t->mac, sizeof(r.mac) - 1);
  strncpy(r.id, t->id, sizeof(r.id) - 1);
  if (model[0]) strncpy(r.model, model, sizeof(r.model) - 1);
  r.uaType = t->uaType;
  r.rssi = (int16_t)t->rssi;
  r.lat = t->lat; r.lon = t->lon;
  r.opLat = t->opLat; r.opLon = t->opLon;
  r.alt = t->alt; r.spd = t->spd;
  r.maxAlt = (int16_t)t->alt;
  r.firstSeen = nowUnix;
  r.lastSeen = nowUnix;
  r.lastSeenMs = now;
  strncpy(r.src, src, sizeof(r.src) - 1);
  s_dirty = true;
}

void storageFlush() {
  if (!s_dirty) return;
  saveFile();
}

// 清空全部架次记录(内存 + LittleFS 文件) — 小程序记录页"清空"联动调用
void storageClear() {
  s_recCount = 0;
  s_dirty = false;
  s_histIdx = 0;
  LittleFS.remove(REC_FILE);
  Serial.println("[storage] 历史记录已清空(内存+文件)");
}

void storageHistReset() { s_histIdx = 0; }

int storageHistNext(char* buf, size_t n, int* remain) {
  // 过滤策略:
  //   - lastSeen=0(未校时期间创建) → 必须下发, 否则新测试记录永远同步不到小程序
  //   - lastSeen 有效且距今 ≤24h → 下发
  //   - lastSeen 有效且距今 >24h → 跳过(防固件 LittleFS 残留的老记录反复污染记录页)
  uint32_t nowUnix = nowUnixSec();
  while (s_histIdx < s_recCount) {
    const RidRecord& r = s_recs[s_histIdx];
    s_histIdx++;
    if (!r.lastSeen || (uint32_t)(nowUnix - r.lastSeen) <= STORAGE_HIST_AGE_SEC) {
      int len = recToJson(r, buf, n, true);   // 下发带 key(小程序去重合并用)
      *remain = s_recCount - s_histIdx;
      return (len > 0) ? len : 0;
    }
  }
  *remain = 0;
  return 0;
}
