#include "ble_uart.h"
#include "config.h"

static NimBLECharacteristic* s_txChar = nullptr;
static BleCmdHandler s_cmdHandler = nullptr;
static volatile bool s_connected = false;

// ============================================================
// BLE 接收: onWrite(NimBLE host task 上下文)必须零堆分配——
// 之前 ch->getValue().getValue<std::string>() 在 host task 里构造
// std::string(堆分配)失败 → bad_alloc → terminate → abort。
// 现改为: 原始指针 memcpy 到栈上 RxPkt → xQueueSend(队列内部拷贝)。
// ============================================================
struct RxPkt { uint16_t len; uint8_t data[256]; };
static QueueHandle_t s_rxQ = nullptr;   // 队列元素 = RxPkt (固定大小, 无堆分配)

class UartServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* srv) override {
    s_connected = true;
    Serial.println("[ble-uart] 手机已连接");
  }
  void onDisconnect(NimBLEServer* srv) override {
    s_connected = false;
    Serial.println("[ble-uart] 手机已断开, 恢复广播");
    NimBLEDevice::getAdvertising()->start();
  }
};

class RxCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* ch) override {
    // 零堆分配: 用 begin()/end() 原始指针, 不构造 std::string
    const NimBLEAttValue& v = ch->getValue();
    size_t n = (size_t)(v.end() - v.begin());
    if (n == 0) return;
    RxPkt pkt;
    pkt.len = (n > sizeof(pkt.data)) ? (uint16_t)sizeof(pkt.data) : (uint16_t)n;
    memcpy(pkt.data, v.begin(), pkt.len);
    xQueueSend(s_rxQ, &pkt, 0);   // 队列内部 memcpy, 全程无堆分配
  }
};

void bleUartInit() {
  NimBLEDevice::init(DEVICE_NAME);
  NimBLEDevice::setPower(ESP_PWR_LVL_P3);  // 发射功率 +6 dBm 左右

  NimBLEServer* srv = NimBLEDevice::createServer();
  srv->setCallbacks(new UartServerCallbacks());

  NimBLEService* svc = srv->createService(NUS_SERVICE_UUID);
  NimBLECharacteristic* rx = svc->createCharacteristic(NUS_RX_UUID,
      NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  rx->setCallbacks(new RxCallbacks());
  s_txChar = svc->createCharacteristic(NUS_TX_UUID, NIMBLE_PROPERTY::NOTIFY);
  svc->start();

  s_rxQ = xQueueCreate(4, sizeof(RxPkt));   // 4 包队列, 每包最多 256B

  NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
  adv->setName(DEVICE_NAME);
  adv->addServiceUUID(NUS_SERVICE_UUID);
  adv->setScanResponse(true);
  adv->start();
  Serial.println("[ble-uart] 广播已启动: RID-Probe");
}

bool bleUartConnected() { return s_connected; }

// 按 MTU 分片发送(微信小程序侧可 setBLEMTU 提高吞吐)
// 注意: 统一在行尾追加 \n —— 手机端按 \n 拆行, 缺 \n 会导致粘包永远拼不出完整行(数据不显示)
void bleUartSend(const char* line) {
  if (!s_txChar || !s_connected) return;
  size_t len = strlen(line);
  char tmp[320];
  if (len + 1 >= sizeof(tmp)) return;   // 超长丢弃
  memcpy(tmp, line, len);
  tmp[len] = '\n';
  tmp[len + 1] = 0;
  len += 1;
  const size_t chunk = 180;
  for (size_t i = 0; i < len; i += chunk) {
    size_t n = min(chunk, len - i);
    s_txChar->setValue((uint8_t*)(tmp + i), n);
    s_txChar->notify(true);
    delay(8);  // 给对端留出处理时间
  }
}

// 主循环轮询: 出队接收包, 重组完整 {...} 命令, 在 loop 上下文调用处理
void bleUartPoll() {
  if (!s_cmdHandler || !s_rxQ) return;
  static std::string pending;   // 分包重组缓冲(loop 上下文堆充足)
  RxPkt pkt;
  while (xQueueReceive(s_rxQ, &pkt, 0) == pdTRUE) {
    Serial.printf("[ble-rx] len=%u data=%.*s\n", pkt.len, (int)pkt.len, (const char*)pkt.data);
    pending.append((const char*)pkt.data, pkt.len);
    while (pending.size() > 0) {
      size_t start = pending.find('{');
      if (start == std::string::npos) { pending.clear(); return; }   // 无 JSON 起点, 丢弃
      size_t end = pending.find('}', start);
      if (end == std::string::npos) { pending.erase(0, start); return; }  // 不完整, 留到下次
      std::string cmd = pending.substr(start, end - start + 1);
      pending.erase(0, end + 1);
      s_cmdHandler(cmd.c_str());
    }
  }
}

void bleUartSetCmdHandler(BleCmdHandler h) { s_cmdHandler = h; }
