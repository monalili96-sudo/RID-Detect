#pragma once
// PMC(SN 第 5-8 位) -> 大疆机型名 对照表
// 来源: 潮鹰 RID PMC 库逆向 (2026-08, data 373 条 + template 52 条合并, 剔除 DJI RID 占位)
// 唯一产品识别码 20 位 = MFC(4) + PMC(4) + SN(12), 大疆机型代码在第 5-8 位
#include <string.h>

static const struct { const char* pmc; const char* model; } s_pmcTable[] = {
  { "F45T", "DJI Mavic 3" },
  { "F4XF", "DJI Mini 3 Pro" },
  { "F5BM", "DJI Matrice 30T" },
  { "F5FH", "DJI Mavic 3E" },
  { "F5FJ", "DJI Matrice 3T" },
  { "F5YH", "DJI Mini 3" },
  { "F67P", "DJI Mavic 3 Classic" },
  { "F67Q", "DJI Mavic 3 Pro" },
  { "F6N8", "DJI Air 3" },
  { "F6Q8", "DJI Mavic 3 Pro" },
  { "F6W8", "DJI Avata 2" },
  { "F6Z9", "DJI Mini 4 Pro" },
  { "F7C6", "DJI T30" },
  { "F7EZ", "DJI T60" },
  { "F7FV", "DJI Matrice 4E" },
  { "F7K3", "DJI Matrice 4T" },
  { "F87L", "DJI Neo" },
  { "F895", "DJI Air 3S" },
  { "F8DB", "DJI M400" },
  { "F8HG", "DJI Matrice 4TD" },
  { "F8LQ", "DJI Mavic 4 Pro" },
  { "F8PJ", "DJI Mini 4K" },
  { "F8ZX", "DJI Agras T70" },
  { "F986", "DJI Mavic 4 Pro" },
  { "F9DE", "DJI Mini 5 Pro" },
  { "F9HE", "DJI Matrice 4T BD" },
  { "F9U0", "DJI Mavic 2" },
  { "FAE3", "DJI T100S" },
  { "FANL", "DJI Mini 5 Pro" },
  { "FB34", "DJI LITO X1" },
  { "G58O", "DJI 精灵4" },
  { "GBVR", "DJI Mavic 2" },
  { "H5H0", "DJI Mavic Air 2" },
  { "H5HR", "DJI Mavic 2" },
  { "H8BR", "DJI Mavic 2" },
  { "H920", "DJI Mavic Air 2" },
  { "H9N0", "DJI M300 RTK" },
  { "HAV0", "DJI Mini 2" },
  { "HCD0", "DJI Mavic Air 2" },
  { "J1E0", "DJI Mavic Air 2" },
  { "J250", "DJI Mini 2" },
  { "J3NR", "DJI Mavic 2" },
  { "J480", "DJI Mini 2" },
  { "J7R0", "DJI Mavic Air 2" },
  { "JAE0", "DJI Mini 2" },
  { "JB70", "DJI Matrice 300 RTK" },
  { "JBK0", "DJI Mini 2" },
  { "K490", "DJI Matrice 300 RTK" },
  { "K5K0", "DJI Matrice 300 RTK" },
  { "K7Q0", "DJI M300 RTK" },
  { "K830", "DJI Matrice 300 RTK" },
  { "K860", "DJI Air 2S" },
  { "KAL0", "DJI Matrice 300 RTK" },
  { "KB70", "DJI Air 2S" },
  { "L290", "DJI Air 2S" },
  { "L2D0", "DJI Mini 2 SE" },
  { "L7C0", "DJI Air 2S" },
  { "N5E0", "DJI Mini 3" },
  { "NAW0", "DJI Mini 3" },
  { "P350", "DJI Mini 3" },
};

// 按 20 位识别码查机型; 未命中返回 nullptr(调用方回退到形态类别)
static const char* pmcModel(const char* id) {
  if (!id || strlen(id) < 8) return nullptr;
  char p[5] = { id[4], id[5], id[6], id[7], 0 };
  for (size_t i = 0; i < sizeof(s_pmcTable) / sizeof(s_pmcTable[0]); i++) {
    if (strcmp(p, s_pmcTable[i].pmc) == 0) return s_pmcTable[i].model;
  }
  return nullptr;
}
