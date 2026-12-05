#pragma once
// GB 46750-2025《民用无人驾驶航空器系统运行识别规范》广播式运行识别消息解码器
//
// 消息格式 (5.2.1, 图3):
//   [数据类型 1B = 255(0xFF)] [版本号 1B = V1.X] [数据长度 1B]
//   [数据标识 3+N B(位图)] [数据内容项(可变, 按表2顺序排列)]
//
// 数据标识位图 (5.2.3, 表2): 每字节 bit7~bit1 = 内容项标志, bit0 = 扩展标志(1=还有下一字节)
//   第1字节: bit7=001 唯一产品识别码, bit6=002 实名登记标志, bit5=003 运行类别,
//            bit4=004 无人机分类, bit3=005 遥控站位置类型, bit2=006 遥控站位置, bit1=007 遥控站高度
//   第2字节: bit7=008 无人机位置, bit6=009 航迹角, bit5=010 地速, bit4=011 相对高度,
//            bit3=012 垂直速度, bit2=013 大地高度, bit1=014 气压高度
//   第3字节: bit7=015 运行状态, bit6=016 坐标系类型, bit5=017 水平精度, bit4=018 垂直精度,
//            bit3=019 速度精度, bit2=020 时间戳, bit1=021 时间戳精度
//
// 注: 部分可选字段(003/005/007/011/012/014)的长度与缩放系数标注"待确认",
//     以标准原文(表3)为准, 首版按常见实现取值, 后续用真实报文校准。

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

// 解码结果 (字段级存在标志 + 值)
typedef struct {
  bool   valid;

  bool   has_product_id;             // 001
  char   product_id[21];             // 001 唯一产品识别码 (20B ASCII, GB/T 41300)

  bool   has_reg_mark;               // 002
  char   reg_mark[9];                // 002 实名登记标志 (8B ASCII, UOM 登记号后8位)

  bool   has_category;               // 003
  uint8_t category;                  // 003 运行类别: 0未定义 1开放类 2特定类 3审定类

  bool   has_drone_class;            // 004
  uint8_t drone_class;               // 004 无人机分类: 0微型 1轻型 2小型 3中型 4大型

  bool   has_rc_pos_type;            // 005
  uint8_t rc_pos_type;               // 005 遥控站位置类型 (取值待确认)

  bool   has_rc_pos;                 // 006
  double rc_lat, rc_lon;             // 006 遥控站位置 (经纬度, ×10^7 小端, 西/南纬负)

  bool   has_rc_alt;                 // 007
  float  rc_alt;                     // 007 遥控站高度 m (2B 有符号 ×2 小端, 缩放待确认)

  bool   has_pos;                    // 008
  double lat, lon;                   // 008 无人机位置 (经纬度, ×10^7 小端)

  bool   has_track;                  // 009
  float  track;                      // 009 航迹角 ° (2B ×10 小端, 0~359.9)

  bool   has_speed;                  // 010
  float  speed;                      // 010 地速 m/s (2B ×10 小端, ≤6553.5)

  bool   has_rel_alt;                // 011
  float  rel_alt;                    // 011 相对高度 m (2B ×2 小端, 缩放待确认)

  bool   has_vspd;                   // 012
  float  vspd;                       // 012 垂直速度 m/s (2B ×10 小端, 缩放待确认)

  bool   has_geo_alt;                // 013
  float  geo_alt;                    // 013 大地高度 m (2B 有符号 ×2 小端, -1000~22767.5)

  bool   has_press_alt;              // 014
  float  press_alt;                  // 014 气压高度 m (2B ×2 小端, 缩放待确认)

  bool   has_status;                 // 015
  uint8_t status;                    // 015 运行状态: 0未报告 1地面 2空中 3紧急 4/5识别失效

  bool   has_cs_type;                // 016
  uint8_t cs_type;                   // 016 坐标系类型 (0=WGS84? 取值待确认)

  bool   has_h_acc;                  // 017
  uint8_t h_acc;                     // 017 水平精度 (NACp 分级)

  bool   has_v_acc;                  // 018
  uint8_t v_acc;                     // 018 垂直精度 (GVA 分级)

  bool   has_s_acc;                  // 019
  uint8_t s_acc;                     // 019 速度精度 (NACv 分级)

  bool   has_timestamp;              // 020
  uint64_t timestamp_ms;             // 020 时间戳 (6B Unix 毫秒, 小端)

  bool   has_ts_acc;                 // 021
  uint8_t ts_acc;                    // 021 时间戳精度
} GB46750_Data;

// 解码一条 GB46750 消息。
// 成功: 返回解析消耗的字节数(含头部与数据标识), out 填充; 失败: 返回负值。
int gb46750_decode(const uint8_t* msg, size_t len, GB46750_Data* out);

#ifdef __cplusplus
}
#endif
