// 双协议扫描器实现
// BLE:  监听 OpenDroneID 服务数据(AD Type 0x16, UUID 0xFFFA), 逐条解码
// WiFi: 混杂模式抓 802.11 帧, 匹配 NAN 组播目的地址 51:6F:9A:01:00:00,
//       在帧体内搜索 vendor-specific 元素(0xDD)里的 ODID 消息并解码
// 解码依赖官方 opendroneid 核心库(opendroneid.h)

#include "scanner.h"
#include "config.h"
#include "ble_uart.h"
#include "storage.h"
#include "buzzer.h"
#include "modem_m800.h"

#include <NimBLEDevice.h>
#include <WiFi.h>
#include "esp_wifi.h"

extern "C" {
#include "opendroneid.h"
#include "gb46750.h"
}

static RidTargets s_targets;

// 最后收到有效侦测数据的时刻(millis): 供 UI 背光省电(连续 10 分钟无数据 → 降亮度)
static uint32_t s_lastDataMs = 0;
uint32_t scannerLastDataMs() { return s_lastDataMs; }

// ---------- UART 输出队列 ----------
// 目标 JSON 之前在 WiFi/BLE 回调(其他 task 上下文)里直接 Serial.println,
// 与主循环的统计行打印并发交错, 把一条完整 JSON 切碎成多段;
// 且 bleUartSend 内部有 delay(8), 在回调里调用会阻塞 Wi-Fi 任务。
// 统一改为: 回调只把 JSON 入队(非阻塞), 主循环 scannerFlushTx() 出队输出。
static QueueHandle_t s_txQ = nullptr;
#define TX_Q_DEPTH 4     // 队列深度: 同目标 1s 节流 + 多目标并发, 4 条够用
#define TX_Q_ITEM  320   // 单条 JSON 最长 ~280B, 320 保险

void scannerFlushTx() {
  if (!s_txQ) return;
  char buf[TX_Q_ITEM];
  while (xQueueReceive(s_txQ, buf, 0) == pdTRUE) {
    Serial.println(buf);
    bleUartSend(buf);
  }
}

// F3411 消息头判定: Byte0 低4位=MessageType, 高4位=ProtoVersion
// 之前误用整字节判断(validMsgType)且要求 Byte1==0x00(即 IDType=0),
// 导致真实带 SN 的消息(0x10/0x12 开头)被跳过, 而 WiFi 帧内 0x00 0x00
// 零字节序列被误判为"空 BasicID"放行 → 满屏 id 空假目标
static bool isF3411Msg(const uint8_t* p) {
  uint8_t msgType = p[0] & 0x0F;
  uint8_t protoVer = p[0] >> 4;
  return msgType <= 5 && protoVer <= 2;
}

// SN/产品ID 有效性: 必须含至少一个可见 ASCII 字符(0x21-0x7E)
// 过滤大疆"空消息"——其 UASID 填满空格(0x20)而非 0x00, 若只查 [0]!=0 会放行
static bool idHasContent(const char* s, int len) {
  for (int i = 0; i < len; i++) {
    if (s[i] >= 0x21 && s[i] <= 0x7E) return true;
  }
  return false;
}

// UASID 形态校验: 严格字母数字 [0-9 A-Z a-z] + 数字≥2 + 长度≥8
// 之前的 0x21-0x7E 范围太宽, 让 | [ ] > @ 等标点骗过校验(如 "437y[>pB>@d" 也通过)
// 现在含任何标点直接判失败, 真实大疆 SN 形如 "1581F8PJC245B0001KGU" 都是纯字母数字
static bool validSnContent(const char* s, int n) {
  int vis = 0, digit = 0;
  for (int i = 0; i < n; i++) {
    unsigned char c = (unsigned char)s[i];
    if (c == 0) break;
    if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'))) {
      return false;   // 含非字母数字字符 → 直接失败
    }
    vis++;
    if (c >= '0' && c <= '9') digit++;
  }
  return vis >= 8 && digit >= 2;
}

// 该帧解码结果是否"有 SN"可上报:
// - BasicID 有效
// - IDType ∈ {1,2,3,4}(F3411: 1序列号 2注册号 3UTM UUID 4特定会话; 0=None, 5-15=保留,
//   实测假阳性常解出 6/12/13 等保留值 → 只认 1-4)
// - UASID 可见字符数 ≥ 8 且含至少 2 个数字(随机数据难凑出, 真实 SN 几乎都有数字)
static bool decodedHasSn(const ODID_UAS_Data& uas) {
  if (!uas.BasicIDValid[0]) return false;
  uint8_t idType = uas.BasicID[0].IDType;
  if (idType < 1 || idType > 4) return false;
  int vis = 0, digit = 0;
  for (int i = 0; i < ODID_ID_SIZE; i++) {
    unsigned char c = (unsigned char)uas.BasicID[0].UASID[i];
    if (c >= 0x21 && c <= 0x7E) vis++;
    if (c >= 0x30 && c <= 0x39) digit++;
  }
  return vis >= 8 && digit >= 2;
}

// 目标整体合法性校验(虚警防御): 位置范围/高度/速度合理性(用户规则)
// 真实 RID: lat∈[-90,90] lon∈[-180,180] alt∈[-1,5000]m spd∈[0,30]m/s
// 随机数据解出的"坐标"经常越界(如 185.5°), 或 OdID 解析错误导致 alt=-10106/spd=6396,
// 必然垃圾; 消费无人机巡航速度 < 30m/s(F3411 spec 0~25.5), >30 必假
static bool looksValidTarget(const RidTarget* t) {
  if (!t->id[0]) return false;
  // 经纬度范围(0,0 = 已知无效位置, 但保留: 经度 0 赤道附近合法 → 不拦截 0)
  if (t->lat != 0 && (t->lat < -90 || t->lat > 90)) return false;
  if (t->lon != 0 && (t->lon < -180 || t->lon > 180)) return false;
  if (t->opLat != 0 && (t->opLat < -90 || t->opLat > 90)) return false;
  if (t->opLon != 0 && (t->opLon < -180 || t->opLon > 180)) return false;
  // 高度: 用户规则 —— 海拔最低 -1m(地面), 上限放宽到 5000m(消费/军用无人机)
  if (t->alt != 0 && (t->alt < -1.0f || t->alt > 5000.0f)) return false;
  // 速度: 用户规则 —— 不可能 > 30m/s; 负速度也视为垃圾
  if (t->spd < 0 || t->spd > 30.0f) return false;
  return true;
}

// 越界字段归零(污染保护): 解码库对"无效位置/无效高度"常填哨兵值
// (经纬度 -100, 高度 -1000 = F3411 spec 定义的"无效值"),
// 若直接写入缓存会覆盖目标已有合法值(老目标被污染 → 屏幕显示 -100 / -1000.0)。
// 归零后: 老目标保留上一次合法值; 新目标显示 "--"(ui.cpp 对 0 坐标/高度显示 --)
static void sanitizeTarget(RidTarget* t) {
  if (!t) return;
  if (t->lat < -90 || t->lat > 90) t->lat = 0;
  if (t->lon < -180 || t->lon > 180) t->lon = 0;
  if (t->opLat < -90 || t->opLat > 90) t->opLat = 0;
  if (t->opLon < -180 || t->opLon > 180) t->opLon = 0;
  if (t->opAlt < -500 || t->opAlt > 10000) t->opAlt = 0;
  // 高度: 用户规则有效范围 [-1, 5000]m (V0.9.3(8) 加严); 越界归零(包括大疆常用的 -1000 无效哨兵)
  if (t->alt != 0 && (t->alt < -1.0f || t->alt > 5000.0f)) t->alt = 0;
}

// 蜂鸣提示防抖(避免同一目标 1s 节流触发下声音连成一片):
// - 新目标"叮咚": 10s 内不重复(多目标同时出现也只响一声)
// - 超高"告警音": 3s 内不重复(持续超高时每 3s 报一次)
static uint32_t s_lastDing = 0;
static uint32_t s_lastAlarm = 0;

static void emitTarget(RidTarget* t) {
  if (!t) return;
  if (!looksValidTarget(t)) return;                          // 虚警过滤: 位置/高度/速度越界即丢弃
  if (t->rssi < RSSI_REPORT_THRESHOLD) return;
  // 蜂鸣提示(随身场景: 小程序切后台/锁屏后由设备发声 —— 微信后台会挂起小程序, 声音只能靠设备)
  uint32_t nowMs = millis();
  bool isNew = (t->lastEmit == 0);          // 首次上报 = 新目标出现
  bool danger = (t->alt > 120.0f);
  if (isNew) {
    if (nowMs - s_lastDing >= 10000) {
      s_lastDing = nowMs;
      if (danger) buzzerAlarm();            // 新目标就超高 → 直接告警音
      else buzzerDingDong();                // 新目标正常 → 叮咚两声
    }
  } else if (danger) {
    if (nowMs - s_lastAlarm >= 3000) {
      s_lastAlarm = nowMs;
      buzzerAlarm();                        // 已有目标变超高 → 告警音(3s 防抖)
    }
  }
  // 节流: 同一目标 1 秒内最多上报一次(大疆 RID 每秒广播大量帧, 过滤重复)
  if (nowMs - t->lastEmit < 1000) return;
  t->lastEmit = nowMs;
  storageRecordUpdate(t);   // 架次记录: 纯内存更新(节流后调用, 频率 1s/目标, 可接受)
  modemEnqueueTarget(t);    // 非阻塞推入 4G 云端批量上报队列
  char buf[300];
  int n = RidTargets::toJson(*t, buf, sizeof(buf));
  if (n <= 0) return;
  buf[n] = 0;
  // 非阻塞入队; 队列满则丢最旧(实时数据优先), 由主循环统一输出,
  // 避免在 Wi-Fi/BLE 回调里直接打印长串导致串口切碎
  if (xQueueSend(s_txQ, buf, 0) != pdTRUE) {
    char drop[TX_Q_ITEM];
    xQueueReceive(s_txQ, drop, 0);
    xQueueSend(s_txQ, buf, 0);
  }
}

static void handleDecoded(const char* mac, int rssi, const char* src, const ODID_UAS_Data& uas) {
  uint32_t now = millis() / 1000;
  s_lastDataMs = millis();   // 有效数据到达 → 刷新省电计时
  bool hasSn = decodedHasSn(uas);
  // 先找已有目标(不新建); 无 SN 的消息(如单独 Location)只在目标已存在时合并,
  // 不新建无 ID 假目标, 避免占满缓存
  RidTarget* t = s_targets.find(mac);
  if (!t) {
    if (!hasSn) return;
    t = s_targets.byMac(mac, now);
    if (!t) return;  // 缓存已满
  }
  // 防 SN 污染: 若该帧 BasicIDValid 但 SN 形态非法(乱码),
  // 拷贝一份清掉 BasicIDValid, 让 applyDecoded 跳过 BasicID 覆盖,
  // 保留已有合法 SN (而非用乱码覆盖)。Location/System 仍正常合并。
  ODID_UAS_Data uasClean = uas;
  if (uasClean.BasicIDValid[0] && !validSnContent((const char*)uasClean.BasicID[0].UASID, ODID_ID_SIZE)) {
    uasClean.BasicIDValid[0] = 0;
  }
  s_targets.applyDecoded(t, uasClean, rssi, src);
  sanitizeTarget(t);   // 越界坐标(-100 哨兵值)归零, 防污染
  emitTarget(t);
}

// GB46750 解码结果合并进目标缓存 (格式头 0xFF, 字段与 F3411 不同)
static void handleGbDecoded(const char* mac, int rssi, const char* src, const GB46750_Data* gb) {
  if (!gb || !gb->valid) return;
  s_lastDataMs = millis();   // 有效数据到达 → 刷新省电计时
  uint32_t now = millis() / 1000;
  bool hasSn = gb->has_product_id && validSnContent(gb->product_id, 20);
  // 无产品ID的消息(仅位置)只合并进已有目标, 不新建无 ID 假目标
  RidTarget* t = s_targets.find(mac);
  if (!t) {
    if (!hasSn) return;
    t = s_targets.byMac(mac, now);
    if (!t) return;  // 缓存已满
  }
  t->rssi = rssi;
  t->src = src;
  // 防 SN 污染: 乱码产品ID 不覆盖已有合法 SN
  if (gb->has_product_id && validSnContent(gb->product_id, 20)) {
    strncpy(t->id, gb->product_id, 20);
    t->id[20] = 0;
    t->idType = 1;  // GB/T 41300 唯一产品识别码 ≈ 序列号类型
  }
  // 注意: GB46750 的 drone_class 是重量分类(0微型~4大型), 语义与 F3411 UAType
  // (固定翼/多旋翼等形态)完全不同 —— 不写入 t->uaType, 否则机型映射错乱
  // (如 Matrice 4T 轻型→class=1→误显示"固定翼")。机型识别由 PMC 表(pmc_db.h)负责。
  if (gb->has_pos) {
    t->lat = (float)gb->lat;
    t->lon = (float)gb->lon;
    t->locValid = true;
  }
  if (gb->has_geo_alt) t->alt = gb->geo_alt;
  if (gb->has_speed) t->spd = gb->speed;
  if (gb->has_track) t->dir = gb->track;
  if (gb->has_rc_pos) {
    t->opLat = (float)gb->rc_lat;
    t->opLon = (float)gb->rc_lon;
  }
  if (gb->has_timestamp) {
    t->unixMs = gb->timestamp_ms;   // 真实时间戳(Unix 毫秒)
  }
  if (gb->has_status) {
    t->status = gb->status;         // 0未报告 1地面 2空中 3紧急
  }
  sanitizeTarget(t);   // 越界坐标(-100 哨兵值)归零, 防污染
  emitTarget(t);
}

// ---------- BLE 扫描 ----------
class AdvertisedDeviceCallbacks : public NimBLEAdvertisedDeviceCallbacks {
  void onResult(NimBLEAdvertisedDevice* adv) override {
    const uint8_t* p = adv->getPayload();
    size_t n = adv->getPayloadLength();
    int rssi = adv->getRSSI();
    std::string mac = adv->getAddress().toString();

    // 解析 AD 结构: [len][type][data] ...
    for (size_t i = 0; i + 2 <= n; i += (p[i] + 1)) {
      uint8_t len = p[i];
      if (len == 0) break;
      uint8_t type = p[i + 1];
      size_t start = i + 2;
      size_t end = i + 1 + len;
      if (end > n) end = n;
      size_t dlen = end - start;
      if (dlen < 2) continue;

      // Service Data - 16-bit UUID: 0x16, UUID(小端) = FA FF → OpenDroneID (ASTM F3411)
      if (type == 0x16 && p[start] == 0xFA && p[start + 1] == 0xFF) {
        size_t msgStart = start + 2;
        // 服务数据里可能连有多条消息: F3411 固定 25B, GB46750 变长(0xFF 开头)
        for (size_t j = msgStart; j + 2 <= end; ) {
          if (p[j] == 0xFF) {   // GB46750: 数据类型固定 255
            GB46750_Data gb;
            int used = gb46750_decode(p + j, end - j, &gb);
            // 有效: 有非零位置 或 产品ID含可见字符(过滤无 GPS 的空位置消息)
            bool gbGot = gb.valid && ((gb.has_pos && (gb.lat != 0 || gb.lon != 0)) ||
                         (gb.has_product_id && idHasContent(gb.product_id, 20)));
            if (used > 0 && gbGot) {
              handleGbDecoded(mac.c_str(), rssi, "ble", &gb);
              j += (size_t)used;
              continue;
            }
          }
          if (isF3411Msg(p + j) && j + ODID_MESSAGE_SIZE <= end) {
            ODID_UAS_Data uas;   // 回调局部缓冲, 避免 WiFi/BLE 回调并发共用全局
            odid_initUasData(&uas);
            decodeOpenDroneID(&uas, p + j);
            // 只认 IDType!=0 且含可见字符的 SN(过滤空消息与假阳性)
            if (decodedHasSn(uas)) handleDecoded(mac.c_str(), rssi, "ble", uas);
            j += ODID_MESSAGE_SIZE;
            continue;
          }
          j++;
        }
      }
    }
  }
};

void scannerStartBle() {
#if RID_BLE_SCAN_ENABLE
  NimBLEScan* scan = NimBLEDevice::getScan();
  scan->setAdvertisedDeviceCallbacks(new AdvertisedDeviceCallbacks(), false);
  scan->setActiveScan(false);       // 被动扫描, 不主动回包
  scan->setInterval(97);
  scan->setWindow(37);
  scan->setDuplicateFilter(false);
  if (scan->isScanning()) return;
  scan->start(BLE_PHASE_MS / 1000, false);
#endif
}

void scannerStopBle() {
  NimBLEDevice::getScan()->stop();
}

// ---------- WiFi 混杂抓包 ----------
static bool s_wifiActive = false;
static int s_wifiChannel = 6;

// 抓包统计(排查用): 总帧/管理帧/数据帧/NAN命中/上报数/F3411特征命中
static uint32_t s_wifiRxTotal = 0, s_wifiRxMgmt = 0, s_wifiRxData = 0;
static uint32_t s_wifiNan = 0, s_wifiOdid = 0, s_wifiF3411Hdr = 0;

static void wifiSniffer(void* buf, wifi_promiscuous_pkt_type_t type) {
  // 只处理管理帧+数据帧(NAN 信标/服务发现=管理帧, NAN 数据路径=数据帧)
  if (type != WIFI_PKT_MGMT && type != WIFI_PKT_DATA) return;
  s_wifiRxTotal++;
  if (type == WIFI_PKT_MGMT) s_wifiRxMgmt++; else s_wifiRxData++;
  wifi_promiscuous_pkt_t* pkt = (wifi_promiscuous_pkt_t*)buf;
  uint8_t* f = pkt->payload;
  int len = pkt->rx_ctrl.sig_len;
  if (len < 30) return;
  if (pkt->rx_ctrl.rssi < RSSI_REPORT_THRESHOLD) return;

  // NAN 组播命中统计: NAN 组播地址前缀 51:6F:9A(含 :00/:01 等变体, 大疆可能用非标准值)
  if (f[4] == 0x51 && f[5] == 0x6F && f[6] == 0x9A) s_wifiNan++;

  char mac[18];
  snprintf(mac, sizeof(mac), "%02x:%02x:%02x:%02x:%02x:%02x",
           f[10], f[11], f[12], f[13], f[14], f[15]);

  // GB46750 消息(0xFF 开头): 全帧滑动搜索(判定严格: 需有效+非零位置或产品ID含字符)
  for (int i = 24; i + 2 <= len; i++) {
    if (f[i] == 0xFF) {
      GB46750_Data gb;
      int used = gb46750_decode(f + i, len - i, &gb);
      bool gbGot = gb.valid && ((gb.has_pos && (gb.lat != 0 || gb.lon != 0)) ||
                   (gb.has_product_id && idHasContent(gb.product_id, 20)));
      if (used > 0 && gbGot) {
        s_wifiOdid++;
        handleGbDecoded(mac, pkt->rx_ctrl.rssi, "wifi", &gb);
        i += used - 1;
      }
    }
  }

  // F3411 / GB42590: 全帧搜索标准 RID 特征 —— OUI=FA:0B:BC + VendType=0x0D。
  // 该 4 字节连续特征同时出现在:
  //   - Beacon 帧的 0xDD 厂商元素内 (DD len FA 0B BC 0D counter msg...)
  //   - NAN Action 帧的厂商属性内 (attr 04 len FA 0B BC 0D counter msg...)
  // 大疆通常用 WiFi NAN 广播 RID(radiotrack 实测), 之前只扫 0xDD 元素导致 NAN 帧全错过;
  // 而 4 字节特征 + 消息结构校验使假阳性率极低(约 1/2^32), 可安全全帧滑动。
  for (int i = 24; i + 8 <= len; i++) {
    if (f[i] == 0xFA && f[i + 1] == 0x0B && f[i + 2] == 0xBC && f[i + 3] == 0x0D) {
      s_wifiF3411Hdr++;               // 标准 RID 特征命中(诊断用)
      int m = i + 5;                  // i+4 = Message Counter(1B), m = 消息起始
      // 消息包形式: 0x0F + SingleMessageSize(25) + MsgPackSize + N x 25B
      if (m + 3 <= len && (f[m] & 0x0F) == 0x0F && f[m + 1] == ODID_MESSAGE_SIZE) {
        uint8_t nmsg = f[m + 2];
        if (nmsg >= 1 && nmsg <= ODID_PACK_MAX_MESSAGES) {
          int total = 3 + (int)nmsg * ODID_MESSAGE_SIZE;
          if (m + total <= len) {
            ODID_UAS_Data uas;
            odid_initUasData(&uas);
            if (odid_message_process_pack(&uas, f + m, (size_t)total) > 0 && decodedHasSn(uas)) {
              s_wifiOdid++;
              handleDecoded(mac, pkt->rx_ctrl.rssi, "wifi", uas);
            }
          }
        }
      }
      // 单条消息形式: msgType 0-5(含 BasicID/Location 等)
      if ((f[m] & 0x0F) <= 5 && m + ODID_MESSAGE_SIZE <= len) {
        ODID_UAS_Data uas;
        odid_initUasData(&uas);
        decodeOpenDroneID(&uas, f + m);
        if (decodedHasSn(uas)) {
          s_wifiOdid++;
          handleDecoded(mac, pkt->rx_ctrl.rssi, "wifi", uas);
        }
      }
      i += 5;                         // 跳过已识别特征, 防重复
    }
  }
}

void scannerWifiPhaseTick() {
  static uint32_t lastHop = 0;
  static const int channels[] = {1, 6, 11, 3, 8, 13};
  uint32_t now = millis();
  if (now - lastHop >= CHANNEL_HOP_MS) {
    lastHop = now;
    static int idx = 0;
    idx = (idx + 1) % (sizeof(channels) / sizeof(channels[0]));
    s_wifiChannel = channels[idx];
    esp_wifi_set_channel(s_wifiChannel, WIFI_SECOND_CHAN_NONE);

    // 抓包统计输出(每 3 秒一次): 确认射频在收帧/能否命中 NAN/ODID
    static uint32_t lastPrint = 0;
    if (now - lastPrint > 3000) {
      lastPrint = now;
      Serial.printf("[wifi] CH:%d 收帧:总%u(管理%u/数据%u) NAN:%u F3411头:%u 上报:%u\n",
                    s_wifiChannel, s_wifiRxTotal, s_wifiRxMgmt, s_wifiRxData,
                    s_wifiNan, s_wifiF3411Hdr, s_wifiOdid);
    }
  }
}

void scannerSetChannel(int ch) {
  if (ch >= 1 && ch <= 13) {
    s_wifiChannel = ch;
    esp_wifi_set_channel(s_wifiChannel, WIFI_SECOND_CHAN_NONE);
  }
}

bool scannerWifiEnabled() { return s_wifiActive; }

int scannerGetChannel() { return s_wifiChannel; }

// ===== 暂停/恢复侦测 (Button2 双击) =====
static bool s_paused = false;

void scannerPause() {
  if (s_paused) return;
  s_paused = true;
  scannerStopBle();
#if RID_WIFI_ENABLE
  esp_wifi_set_promiscuous(false);   // 停止 WiFi 混杂抓包
#endif
  Serial.println("[scan] 侦测已暂停");
}

void scannerResume() {
  if (!s_paused) return;
  s_paused = false;
#if RID_WIFI_ENABLE
  esp_wifi_set_promiscuous(true);    // 恢复 WiFi 抓包
#endif
  scannerStartBle();
  Serial.println("[scan] 侦测已恢复");
}

bool scannerPaused() { return s_paused; }

// 目标列表只读访问(供屏幕 UI 使用)
int scannerTargetCount() { return s_targets.count; }
const RidTarget* scannerTargetAt(int idx) {
  if (idx < 0 || idx >= s_targets.count) return nullptr;
  return &s_targets.targets[idx];
}

void scannerPrune(uint32_t nowSec) {
  // 先刷新即将删除的目标记录(结束时间更贴近真实丢失时刻)
  for (int i = 0; i < s_targets.count; i++) {
    if ((int)(nowSec - s_targets.targets[i].lastSeen) >= TARGET_STALE_SEC)
      storageRecordUpdate(&s_targets.targets[i]);
  }
  int n = s_targets.prune(nowSec);
  if (n < s_targets.count) Serial.printf("[scan] 目标清理, 存活 %d\n", n);
}

void scannerInit() {
  s_lastDataMs = millis();   // 开机起算省电计时(避免刚开机就被判定为"长期无数据")
  s_txQ = xQueueCreate(TX_Q_DEPTH, TX_Q_ITEM);
#if RID_WIFI_ENABLE
  // 以 STA 模式启动 WiFi 后进入混杂抓包
  WiFi.mode(WIFI_STA);
  esp_wifi_set_promiscuous_rx_cb(wifiSniffer);
  esp_wifi_set_promiscuous(true);
  s_wifiActive = true;
  esp_wifi_set_channel(s_wifiChannel, WIFI_SECOND_CHAN_NONE);
  Serial.println("[wifi] 混杂抓包已启动");
#endif
}
