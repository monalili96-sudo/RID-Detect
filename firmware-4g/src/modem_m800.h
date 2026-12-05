#pragma once
// modem_m800.h - 银尔达 M800ZG (EG800Z-CN) 4G + GPS 与 CloudBase rid-api 对接模块

#include <stdint.h>
#include <stdbool.h>

struct RidTarget;

struct ModemSnapshot {
  bool uartOk;
  uint32_t baud;
  bool simReady;
  int csq;
  int bars4g;          // 0..4
  bool netReg;         // CEREG 1/5
  bool pdpOk;          // QIACT OK
  bool cloudConfigured;
  bool cloudLoggedIn;
  bool usingFallback;  // true=当前正在使用备用 GCP (<YOUR_GCP_SERVER_IP>)
  bool gpsOn;
  bool gpsFixed;
  int gpsSats;
  double gpsLatWgs84;  // WGS-84
  double gpsLonWgs84;  // WGS-84
  uint32_t lastUploadOkMs;
  uint32_t uploadCount;
  char lastErr[48];
};

void modemInit();
void modemEnqueueTarget(const RidTarget* t);
void modemGetSnapshot(ModemSnapshot* out);

// 运行时写入云端配置 (保存到 NVS namespace="cloud", 立即触发重连; fallbackUrl 可为空保持默认备用)
void modemSetCloudConfig(const char* url, const char* user, const char* pass, const char* fallbackUrl = nullptr);
void modemGetCloudConfig(char* url, int urlN, char* user, int userN);

// 工具: WGS-84 -> GCJ-02 (与 CloudBase Web 地图 / 高德底图严格一致)
void coordWgs84ToGcj02(double wLat, double wLon, double* gLat, double* gLon);
