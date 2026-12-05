// device_sn.cpp - 设备序列号 (NVS 存储)
#include "device_sn.h"
#include <Arduino.h>
#include <Preferences.h>
#include <string.h>

static Preferences s_prefs;

// ===== Luhn mod-34: 字符集 =====
// 0-9 → 0-9; A-Z 排除 O/I → 10-33 (共 34 个字符)
static const char kCharset[] = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ";  // 34 字符, 无 O/I

static int charVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'A' && c <= 'Z') {
    int v = c - 'A' + 10;
    if (c == 'O') return -1;   // 禁用
    if (c == 'I') return -1;   // 禁用
    // A=10..N=23, P=25.. (O 跳过), 实际: A-I=10-18, J-N=19-23, P-Z=24-33
    if (c > 'O') v--;          // 跳过 O
    if (c > 'I') v--;          // 跳过 I
    return v;
  }
  return -1;
}

static char valChar(int v) {
  if (v < 0 || v >= 34) return '?';
  return kCharset[v];
}

// 由前 11 位计算校验字符 (Luhn mod-34: 从右往左, 偶数位×2, 累加, (34-sum%34)%34)
char snChecksumChar(const char* sn11) {
  int sum = 0;
  // 从右往左遍历前 11 位 (索引 10..0)
  for (int i = SN_LEN - 2, pos = 0; i >= 0; i--, pos++) {
    int v = charVal(sn11[i]);
    if (v < 0) return '?';
    if (pos & 1) v *= 2;       // 偶数位(从右数第2、4、6...)×2
    if (v >= 34) v -= 34;      // mod 34
    sum += v;
  }
  return valChar((34 - (sum % 34)) % 34);
}

// 校验: 长度 + 字符集 + 校验位
bool snValid(const char* sn) {
  if (!sn || strlen(sn) != SN_LEN) return false;
  // 字符集检查(前 11 位)
  for (int i = 0; i < SN_LEN - 1; i++) {
    if (charVal(sn[i]) < 0) return false;
  }
  // 校验位检查
  char calc = snChecksumChar(sn);
  return sn[SN_LEN - 1] == calc;
}

// 读取 SN (无则返回默认值)
void snGet(char* buf, int n) {
  if (!buf || n < SN_LEN + 1) return;
  String saved = s_prefs.getString("sn", "");
  if (saved.length() == SN_LEN && snValid(saved.c_str())) {
    strncpy(buf, saved.c_str(), n - 1);
    buf[n - 1] = 0;
  } else {
    // 无有效 SN → 默认值(出厂样机)
    strncpy(buf, SN_DEFAULT, n - 1);
    buf[n - 1] = 0;
  }
}

// 写入 SN (校验合法才写)
bool snSet(const char* sn) {
  if (!snValid(sn)) {
    Serial.printf("[sn] 拒绝非法 SN: %s (长度/字符/校验位不对)\n", sn ? sn : "(null)");
    return false;
  }
  bool ok = s_prefs.putString("sn", sn);
  if (ok) Serial.printf("[sn] 已写入: %s\n", sn);
  return ok;
}

// NVS 初始化(由 setup 调用)
void snInit() {
  s_prefs.begin("device", false);   // "device" namespace, RW 模式
  char sn[SN_LEN + 1];
  snGet(sn, sizeof(sn));
  Serial.printf("[sn] 设备序列号: %s\n", sn);
}
