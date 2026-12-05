// 用真实 GB46750 BLE 报文验证解码器
// 报文来源: 51cto 博客示例 (服务数据段, 已去掉 AD 头 0x53 0x16 0xFA 0xFF)
#include <stdio.h>
#include <string.h>
#include "gb46750.h"

int main(void) {
  // 从示例报文提取的服务数据内容 (0x53 长度 + 0x16 类型 + FA FF UUID 之后的部分)
  // 原始: 0D31FF2148FFFFFE313131... (0D = 应用标识, 31 = 广播计数器, FF=类型, 21=版本, 48=长度, FFFE=标识)
  const uint8_t msg[] = {
    0xFF, 0x21, 0x48,
    0xFF, 0xFF, 0xFE,
    0x31,0x31,0x31,0x31,0x31,0x31,0x31,0x31,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,  // 001 唯一产品识别码(20B)
    0x31,0x31,0x31,0x31,0x31,0x31,0x31,0x31,  // 002 实名登记标志(8B)
    0x01,  // 003 运行类别=开放类
    0x04,  // 004 无人机分类=大型
    0x01,  // 005 遥控站位置类型
    0x00,0xEF,0x1C,0x0D, 0x80,0x6E,0x5A,0x43,  // 006 遥控站位置 lat/lon ×10^7 LE
    0x80,0x96,  // 007 遥控站高度
    0x00,0xEF,0x1C,0x0D, 0x80,0x6E,0x5A,0x43,  // 008 无人机位置
    0x5A,0x00,  // 009 航迹角 ×10 LE
    0x04,0x00,  // 010 地速 ×10 LE
    0xD2,0x07,  // 011 相对高度
    0x02,       // 012 垂直速度 (1B)
    0xD2,0x07,  // 013 大地高度 ×2 LE
    0xD2,0x07,  // 014 气压高度
    0x01,  // 015 运行状态=地面
    0x01,  // 016 坐标系类型
    0x0C,  // 017 水平精度
    0x06,  // 018 垂直精度
    0x03,  // 019 速度精度
    0x7C,0x6F,0x00,0x00,0x00,0x00,  // 020 时间戳 Unix ms LE
    0x01   // 021 时间戳精度
  };

  GB46750_Data gb;
  int used = gb46750_decode(msg, sizeof(msg), &gb);
  printf("decode ret=%d (expect 3+3+72=78)\n", used);
  if (used <= 0 || !gb.valid) {
    printf("DECODE FAILED\n");
    return 1;
  }
  printf("product_id = \"%s\" (expect 11111111)\n", gb.product_id);
  printf("reg_mark   = \"%s\"\n", gb.reg_mark);
  printf("category   = %u (expect 1=开放类)\n", gb.category);
  printf("drone_class= %u (expect 4=大型)\n", gb.drone_class);
  printf("rc_pos     = %.6f, %.6f\n", gb.rc_lat, gb.rc_lon);
  printf("uas_pos    = %.6f, %.6f (expect ~21.99785, 113.00553)\n", gb.lat, gb.lon);
  printf("track      = %.1f deg (expect 9.0)\n", gb.track);
  printf("speed      = %.1f m/s (expect 0.4)\n", gb.speed);
  printf("geo_alt    = %.1f m\n", gb.geo_alt);
  printf("status     = %u (expect 1=地面)\n", gb.status);
  printf("timestamp  = %llu ms\n", (unsigned long long)gb.timestamp_ms);

  // 断言关键字段
  int fail = 0;
  if (strncmp(gb.product_id, "11111111", 8) != 0) fail |= 1;
  if (gb.category != 1) fail |= 2;
  if (gb.drone_class != 4) fail |= 4;
  if (gb.track < 8.9f || gb.track > 9.1f) fail |= 8;
  if (gb.speed < 0.3f || gb.speed > 0.5f) fail |= 16;
  if (gb.status != 1) fail |= 32;
  if (fail) {
    printf("ASSERT FAILED mask=0x%x\n", fail);
    return 1;
  }
  printf("ALL ASSERTIONS PASSED\n");
  return 0;
}
