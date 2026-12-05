#pragma once
// storage.h - 侦测记录持久化(LittleFS) + 连接后历史下发
// 记录单位 = 架次: 同机(MAC)两次信号间隔 >10 分钟 → 新架次独立记录(与小程序端一致)
// 存储: LittleFS 挂载 SPIFFS 分区(default_16MB.csv 的 spiffs 0xc90000, 3.375MB)
//       内存保留 STORAGE_MAX_RECORDS 条, 主循环周期 storageFlush() 全量重写文件

#include <stdint.h>
#include <stddef.h>   // size_t

#define STORAGE_MAX_RECORDS 100    // 最多保留 100 个架次
#define STORAGE_FLUSH_MS   15000   // 主循环落盘周期(毫秒)
#define STORAGE_HIST_MAX   50      // hist 命令一次下发最多条数
#define STORAGE_HIST_AGE_SEC (24 * 3600)  // hist 只下发最近 24h 的记录(防止老记录污染记录页)

struct RidTarget;

void storageInit();                            // 挂载 LittleFS + 载入历史
void storageRecordUpdate(const RidTarget* t);  // 架次划分 + 内存更新(纯内存, 可回调上下文调用)
void storageFlush();                           // dirty 时全量写文件
void storageClear();                           // 清空全部架次记录(内存+文件) — {"cmd":"histclear"}
void storageHistReset();                       // 重置历史取数游标
int  storageHistNext(char* buf, size_t n, int* remain);  // 逐条取历史(最新在前), 返回行长度, 0=取完
