// device_sn.h - 设备序列号 (NVS 存储, 断电不丢)
// 格式: CY + YYMM(4) + 型号(2) + 流水(3) + 校验(1) = 12 位
// 例: CY260801000F (CY 潮鹰 | 2608 2026年08月 | 01 型号=H589+ | 000 流水 | F 校验位)
// 校验: Luhn mod-34 (字符集 0-9 + A-Z 排除 O/I, 共 34 字符)
#pragma once
#include <stdbool.h>

// SN 固定长度(含校验位)
#define SN_LEN 12

// 出厂默认序列号(第一台样机)
#define SN_DEFAULT "CY2608010001"

// NVS 初始化(由 setup 调用)
void snInit();

// 读取设备序列号(无则返回默认值, 结果写入 buf)
void snGet(char* buf, int n);

// 写入设备序列号到 NVS (持久化, 断电不丢)
// 返回 true=成功; false=参数非法(长度/字符/校验位错误)或 NVS 写入失败
bool snSet(const char* sn);

// 校验: 是否合法 SN (长度 12 + 字符集正确 + 校验位通过)
bool snValid(const char* sn);

// 由前 11 位计算校验字符 (返回校验位字符, 如 'F')
char snChecksumChar(const char* sn11);
