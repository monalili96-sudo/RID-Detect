#pragma once
// BLE UART 外设(从机): 手机小程序通过该服务接收 JSON 数据
// 服务 UUID 与 Nordic UART Service (NUS) 一致, 方便通用调试工具

#include <NimBLEDevice.h>

#define NUS_SERVICE_UUID "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define NUS_RX_UUID      "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
#define NUS_TX_UUID      "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

void bleUartInit();
void bleUartSend(const char* line);
bool bleUartConnected();
void bleUartPoll();   // 主循环轮询: 处理 BLE 接收缓冲中的完整命令(在 loop 上下文执行)

// 收到手机下行命令(如 {"cmd":"status"}) 时回调
typedef void (*BleCmdHandler)(const char* json);
void bleUartSetCmdHandler(BleCmdHandler h);
