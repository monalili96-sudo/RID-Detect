// GB 46750-2025 广播式运行识别消息解码器实现
// 见 gb46750.h 头部注释的格式说明

#include "gb46750.h"
#include <string.h>

// 小端读取辅助
static inline uint16_t le16(const uint8_t* p) {
  return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static inline int32_t le32(const uint8_t* p) {
  return (int32_t)((uint32_t)p[0] | ((uint32_t)p[1] << 8) |
                   ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24));
}

static inline uint64_t le64n(const uint8_t* p, int n) {
  uint64_t v = 0;
  for (int i = 0; i < n; i++) v |= (uint64_t)p[i] << (8 * i);
  return v;
}

// 21 个内容项的长度表(字节)
// 序号: 001 002 003 004 005 006 007 | 008 009 010 011 012 013 014 | 015 016 017 018 019 020 021
// 注: 已用真实 GB46750 BLE 报文(数据长度=72B)核对: 012 垂直速度 = 1B
static const uint8_t s_itemLen[21] = {
  20, 8, 1, 1, 1, 8, 2,          // 001~007
  8, 2, 2, 2, 1, 2, 2,           // 008~014
  1, 1, 1, 1, 1, 6, 1            // 015~021
};

int gb46750_decode(const uint8_t* msg, size_t len, GB46750_Data* out) {
  if (!msg || !out || len < 4) return -1;
  memset(out, 0, sizeof(*out));

  // 5.2.1: 数据类型固定 255 (0xFF)
  if (msg[0] != 0xFF) return -2;

  // 版本号: 前3位固定 "001" (0b001xxxxx)
  if ((msg[1] & 0xE0) != 0x20) return -3;

  // 数据长度 = 数据内容项的字节数
  size_t bodyLen = msg[2];
  if (bodyLen == 0 || bodyLen > 200) return -4;

  // 解析数据标识位图 (从 msg[3] 开始)
  bool content[22] = {false};
  int  idByte = 0;
  size_t idx = 3;
  uint8_t b;
  do {
    if (idx >= len) return -5;
    b = msg[idx++];
    if (idByte >= 3) return -6;   // 标准只定义 3 字节(21 项)
    for (int bit = 0; bit < 7; bit++) {
      if (b & (0x80 >> bit)) {
        int item = idByte * 7 + bit + 1;
        if (item >= 1 && item <= 21) content[item] = true;
      }
    }
    idByte++;
  } while ((b & 0x01) != 0);      // bit0 = 扩展标志

  // 校验: 内容项总长应等于 bodyLen (宽松: 只做边界检查)

  // 依次解析发送的内容项 (固定顺序 001,002,...,021)
  for (int item = 1; item <= 21; item++) {
    if (!content[item]) continue;
    size_t il = s_itemLen[item - 1];
    if (idx + il > len) return -7;   // 越界
    const uint8_t* f = msg + idx;

    switch (item) {
      case 1:  memcpy(out->product_id, f, 20); out->product_id[20] = 0;
               out->has_product_id = true; break;
      case 2:  memcpy(out->reg_mark, f, 8); out->reg_mark[8] = 0;
               out->has_reg_mark = true; break;
      case 3:  out->category = f[0]; out->has_category = true; break;
      case 4:  out->drone_class = f[0]; out->has_drone_class = true; break;
      case 5:  out->rc_pos_type = f[0]; out->has_rc_pos_type = true; break;
      case 6:  out->rc_lat = (double)le32(f) / 1e7;
               out->rc_lon = (double)le32(f + 4) / 1e7;
               out->has_rc_pos = true; break;
      case 7:  out->rc_alt = (float)(int16_t)le16(f) / 2.0f;   // ×2 小端 (缩放待确认)
               out->has_rc_alt = true; break;
      case 8:  out->lat = (double)le32(f) / 1e7;
               out->lon = (double)le32(f + 4) / 1e7;
               out->has_pos = true; break;
      case 9:  out->track = (float)le16(f) / 10.0f;             // ×10 小端
               out->has_track = true; break;
      case 10: out->speed = (float)le16(f) / 10.0f;             // ×10 小端
               out->has_speed = true; break;
      case 11: out->rel_alt = (float)(int16_t)le16(f) / 2.0f;   // ×2 (缩放待确认)
               out->has_rel_alt = true; break;
      case 12: out->vspd = (float)(int16_t)le16(f) / 10.0f;     // ×10 (缩放待确认)
               out->has_vspd = true; break;
      case 13: out->geo_alt = (float)(int16_t)le16(f) / 2.0f;   // ×2 小端
               out->has_geo_alt = true; break;
      case 14: out->press_alt = (float)(int16_t)le16(f) / 2.0f; // ×2 (缩放待确认)
               out->has_press_alt = true; break;
      case 15: out->status = f[0]; out->has_status = true; break;
      case 16: out->cs_type = f[0]; out->has_cs_type = true; break;
      case 17: out->h_acc = f[0]; out->has_h_acc = true; break;
      case 18: out->v_acc = f[0]; out->has_v_acc = true; break;
      case 19: out->s_acc = f[0]; out->has_s_acc = true; break;
      case 20: out->timestamp_ms = le64n(f, 6); out->has_timestamp = true; break;
      case 21: out->ts_acc = f[0]; out->has_ts_acc = true; break;
    }
    idx += il;
  }

  // 一致性校验: 消耗的内容项字节数应等于声明的数据长度 bodyLen
  // (防止字段长度表错误导致静默错位; 若真实报文不符, 说明长度表需按标准原文校准)
  size_t contentConsumed = idx - (3 + (size_t)idByte);
  if (contentConsumed != bodyLen) return -8;

  out->valid = true;
  return (int)idx;  // 返回消耗的总字节数
}
