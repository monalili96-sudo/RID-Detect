#pragma once
// 目标缓存 + JSON 序列化 (header-only)
// 将 OpenDroneID 解码结果合并成"每台无人机一条记录", 输出给手机端的一行 JSON

#include <Arduino.h>
#include <string.h>

extern "C" {
#include "opendroneid.h"
}

#include "config.h"

// 单条目标记录
struct RidTarget {
  char   mac[18];        // 设备 MAC(用于去重)
  char   id[21];         // BasicID UASID(序列号/注册号)
  int    idType = -1;    // ID 类型(-1 未知)
  int    uaType = -1;    // 航空器类型
  float  lat = 0, lon = 0, alt = 0;      // 无人机位置(经纬度/海拔m)
  float  spd = 0, dir = 0;               // 地速 m/s, 航向°
  float  opLat = 0, opLon = 0, opAlt = 0;// 操作员/起飞点位置
  float  rssi = -127;    // 最近一次信号强度 dBm
  const char* src = "ble";// 来源: ble / wifi
  uint32_t lastSeen = 0; // 最后收到时间(秒, 取 millis()/1000)
  uint32_t lastEmit = 0; // 上次上报时间(毫秒, 节流用: 同目标 1s 最多上报一次)
  bool   locValid = false;
  uint64_t unixMs = 0;   // GB46750 真实时间戳(Unix 毫秒), 0=未知
  int    status = -1;    // 运行状态: -1未知 0未报告 1地面 2空中 3紧急
};

// 以 MAC 为键的目标缓存
class RidTargets {
public:
  RidTargets() { clear(); }

  void clear() {
    count = 0;
    memset(targets, 0, sizeof(targets));
  }

  // 只按 MAC 查找(不新建); 找不到返回 nullptr
  RidTarget* find(const char* mac) {
    for (int i = 0; i < count; i++) {
      if (strcmp(targets[i].mac, mac) == 0) return &targets[i];
    }
    return nullptr;
  }

  // 按 MAC 查找; 找不到且未满则新建; 返回 nullptr 表示缓存满
  RidTarget* byMac(const char* mac, uint32_t nowSec) {
    for (int i = 0; i < count; i++) {
      if (strcmp(targets[i].mac, mac) == 0) {
        targets[i].lastSeen = nowSec;
        return &targets[i];
      }
    }
    if (count >= MAX_TARGETS) return nullptr;
    RidTarget* t = &targets[count++];
    memset(t, 0, sizeof(RidTarget));
    strncpy(t->mac, mac, 17);
    t->rssi = -127;
    t->lastSeen = nowSec;
    t->src = "ble";
    return t;
  }

  // 清理过期目标, 返回存活数量
  int prune(uint32_t nowSec) {
    int keep = 0;
    for (int i = 0; i < count; i++) {
      if ((int)(nowSec - targets[i].lastSeen) < TARGET_STALE_SEC) {
        if (keep != i) targets[keep] = targets[i];
        keep++;
      }
    }
    count = keep;
    return count;
  }

  // 把 OpenDroneID 解码结果合并进目标 t, 并填充来源与信号
  void applyDecoded(RidTarget* t, const ODID_UAS_Data& u, int rssi, const char* src) {
    t->rssi = rssi;
    t->src = src;
    if (u.BasicIDValid[0]) {
      t->idType = u.BasicID[0].IDType;
      t->uaType = u.BasicID[0].UAType;
      char tmp[21];
      memcpy(tmp, u.BasicID[0].UASID, ODID_ID_SIZE);
      tmp[ODID_ID_SIZE] = 0;
      // 去除尾部空白
      for (int i = ODID_ID_SIZE - 1; i >= 0 && (tmp[i] == 0 || tmp[i] == ' '); i--) tmp[i] = 0;
      strncpy(t->id, tmp, 20);
    }
    if (u.LocationValid) {
      t->lat   = (float)u.Location.Latitude;
      t->lon   = (float)u.Location.Longitude;
      t->alt   = u.Location.AltitudeGeo;
      t->spd   = u.Location.SpeedHorizontal;
      t->dir   = u.Location.Direction;
      t->locValid = true;
    }
    if (u.SystemValid) {
      t->opLat = (float)u.System.OperatorLatitude;
      t->opLon = (float)u.System.OperatorLongitude;
      t->opAlt = u.System.OperatorAltitudeGeo;
    }
  }

  // JSON 字符串安全清洗: UASID/产品ID 可能含原始二进制/控制字符(大疆用 0x20 填充,
  // 也可能含 0x01-0x1F 等), 直接拼进 JSON 会让串口监控器 json.loads 和
  // 小程序 JSON.parse 解析失败 → 非可打印字节(含引号/反斜杠)统一替换为 '.'
  static void jsonSafeStr(char* dst, const char* src, size_t n) {
    size_t j = 0;
    for (size_t i = 0; i < n - 1 && src[i]; i++) {
      unsigned char c = (unsigned char)src[i];
      if (c >= 0x20 && c <= 0x7E && c != '"' && c != '\\') dst[j++] = (char)c;
      else dst[j++] = '.';
      if (j >= n - 1) break;
    }
    dst[n - 1] = 0;
  }

  // 把目标序列化为一行 JSON (写入 buf, 返回长度)
  static int toJson(const RidTarget& t, char* buf, size_t n) {
    char macS[18], idS[21];
    jsonSafeStr(macS, t.mac, sizeof(macS));
    jsonSafeStr(idS, t.id, sizeof(idS));
    char latS[16], lonS[16], opLatS[16], opLonS[16], opAltS[16], altS[12], spdS[12], dirS[12];
    dtostrf(t.lat, 1, 6, latS);
    dtostrf(t.lon, 1, 6, lonS);
    dtostrf(t.opLat, 1, 6, opLatS);
    dtostrf(t.opLon, 1, 6, opLonS);
    dtostrf(t.opAlt, 1, 6, opAltS);
    dtostrf(t.alt, 1, 1, altS);
    dtostrf(t.spd, 1, 1, spdS);
    dtostrf(t.dir, 1, 0, dirS);
    return snprintf(buf, n,
      "{\"t\":\"d\",\"mac\":\"%s\",\"rssi\":%d,\"id\":\"%s\",\"id_type\":%d,\"ua_type\":%d,"
      "\"lat\":%s,\"lon\":%s,\"alt\":%s,\"spd\":%s,\"dir\":%s,"
      "\"op_lat\":%s,\"op_lon\":%s,\"op_alt\":%s,\"src\":\"%s\",\"ts\":%lu,\"ut\":%llu}",
      macS, (int)t.rssi, idS, t.idType, t.uaType,
      latS, lonS, altS, spdS, dirS,
      opLatS, opLonS, opAltS, t.src, (unsigned long)t.lastSeen, (unsigned long long)t.unixMs);
  }

  // 状态行 JSON(设备自检/调试)
  static int statusJson(char* buf, size_t n, int phase, int channel, int bleRssi) {
    return snprintf(buf, n,
      "{\"t\":\"s\",\"state\":\"%s\",\"ch\":%d,\"rssi\":%d,\"uptime\":%lu}",
      phase == 0 ? "scan" : "wifi", channel, bleRssi, (unsigned long)(millis() / 1000));
  }

  RidTarget targets[MAX_TARGETS];
  int count = 0;
};
