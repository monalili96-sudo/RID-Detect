#pragma once
// 双协议扫描器: BLE 广告扫描 + WiFi 混杂抓包, 解码后走统一上报

#include "rid_targets.h"

void scannerInit();
void scannerStartBle();     // 开始一轮 BLE 扫描
void scannerStopBle();      // 停止 BLE 扫描(进入 WiFi 相位)
void scannerWifiPhaseTick();// WiFi 相位内的信道跳频
bool scannerWifiEnabled();  // 当前是否处于 WiFi 相位
void scannerSetChannel(int ch);
int  scannerGetChannel();
void scannerPrune(uint32_t nowSec);  // 清理过期目标
void scannerFlushTx();  // 主循环调用: 把待上报 JSON 队列输出到串口+BLE(避免回调里打印切碎)

// 暂停/恢复侦测(Button2 双击): 停止 BLE 扫描 + WiFi 抓包; BLE UART 服务保留
void scannerPause();
void scannerResume();
bool scannerPaused();

// 目标列表只读访问(供屏幕 UI 使用)
int  scannerTargetCount();
const RidTarget* scannerTargetAt(int idx);

// 最后收到有效侦测数据的时刻(millis), 供 UI 做背光省电判断
uint32_t scannerLastDataMs();
