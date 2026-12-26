#pragma once
// RID 4G+GPS 便携侦测器 - 硬件与云端配置
// 支持双硬件目标:
//   - 默认 (env:t-display-s3) : V1 H589 (LILYGO T-Display-S3 170x320 触控横屏 + M800ZG)
//   - RID_HW_V2 (env:esp32s3-v2): V2-CoreBoard (ESP32-S3-N16R8 + M280 2.8" IPS 240x320 竖屏 + 双按键/双灯 + M800ZG)

// BLE 广播名(手机 App / 小程序按此前缀过滤设备)
#define DEVICE_NAME "RID-Probe"

#ifdef RID_HW_V2
// ==================== V2-CoreBoard 硬件配置 ====================
#define FW_VERSION          "V2.0.0"
#define FW_BUILD_TAG        "-4G"
#define FW_MODEL_ID         "V2-Core"
#define FW_DEVELOPER        "潮鹰科技 · RID Detect"

#define UI_HAS_TOUCH        0
#define UI_PORTRAIT_240X320 1

// 电池 ADC: GPIO1 (J_S3R.4, ADC1_CH0), 100k/100k 1/2 分压 + 100nF 滤波
#define BAT_ADC_PIN         1

// 贴片无源电磁蜂鸣器 MLT-8530 (2.7kHz 谐振, 经 Q1 2N7002 低侧驱动 + D2 续流)
#define BUZZER_ENABLE       1
#define BUZZER_PIN          7
#define BUZZER_ACTIVE_HIGH  0   // 0=LEDC PWM 驱动无源蜂鸣器(严禁直流拉高!)

// 物理按键与状态指示灯 (均带 10k 硬件上拉 + 100nF 防抖, 按下为 LOW)
#define KEY_PAGE_PIN        4   // K1: 短按翻页, 长按回首页
#define KEY_MUTE_PIN        5   // K2: 短按静音开关, 长按暂停/恢复侦测
#define LED_K1_PIN          6   // 白灯(J_S3L.6): 工作/扫描/目标追踪指示 (HIGH 点亮)
#define LED_K2_PIN          15  // 红灯(J_S3L.8): 目标告警/静音提示 (HIGH 点亮)

// M800ZG (EG800Z-CN) 4G + GPS 模组串口与硬件复位
#define M800_ENABLE         1
#define M800_TX_PIN         17  // ESP32 GPIO17 (J_S3L.10) -> M800ZG Pin 3 (RXD)
#define M800_RX_PIN         18  // ESP32 GPIO18 (J_S3L.11) <- M800ZG Pin 4 (TXD)
#define M800_RST_PIN        16  // ESP32 GPIO16 (J_S3L.9)  -> R11(1k) -> M800ZG Pin 6 (RST)

#else
// ==================== V1 H589 (T-Display-S3) 硬件配置 ====================
#define FW_VERSION          "V1.0.0"
#define FW_BUILD_TAG        "-4G"
#define FW_MODEL_ID         "H589"
#define FW_DEVELOPER        "RID Detect"

#define UI_HAS_TOUCH        1
#define UI_PORTRAIT_240X320 0

#define BAT_ADC_PIN         4

// 蜂鸣器提示音: 外接高电平触发有源蜂鸣器 MH-FMG 到 GPIO1 + GND
#define BUZZER_ENABLE       1
#define BUZZER_PIN          1
#define BUZZER_ACTIVE_HIGH  1   // 1=高电平触发(MH-FMG有源), 0=LEDC无源蜂鸣器

// M800ZG (EG800Z-CN) 4G + GPS 模组配置
#define M800_ENABLE         1
#define M800_TX_PIN         12  // H589 GPIO12 (TX1) -> M800ZG RXD
#define M800_RX_PIN         13  // H589 GPIO13 (RX1) -> M800ZG TXD
#define M800_RST_PIN        11  // H589 GPIO11 -> M800ZG RST (仅作保留引脚)
#endif

// 射频侦测开关
#define RID_WIFI_ENABLE     1   // WiFi 混杂抓包(检测 NAN 广播帧)
#define RID_BLE_SCAN_ENABLE 1   // BLE 广告扫描(OpenDroneID 0xFFFA)

// 相位时长(ESP32 只有一颗 2.4G 射频, WiFi/BLE 分时轮换)
#define WIFI_PHASE_MS       4000
#define BLE_PHASE_MS        4000

// WiFi 信道轮换间隔
#define CHANNEL_HOP_MS      400

// 上报阈值(dBm)
#define RSSI_REPORT_THRESHOLD (-100)

// 目标缓存上限 & 超时清理(秒)
#define MAX_TARGETS         8
#define TARGET_STALE_SEC    60

// ================= 主备双云 API 配置（主用国内 CloudBase · 备用 Google Cloud <YOUR_GCP_SERVER_IP>）=================
// 支持编译期预置，也支持通过 USB串口 / BLE 发送 {"cmd":"cloudcfg","url":"...","url2":"...","user":"...","pass":"..."} 写入 NVS
#define CLOUD_BASE_URL           "https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api"
#define CLOUD_FALLBACK_URL       "http://<YOUR_GCP_SERVER_IP>/api"
#define CLOUD_DEFAULT_USER       "<YOUR_CLOUD_USER>"
#define CLOUD_DEFAULT_PASS       "<YOUR_CLOUD_PASSWORD>"
#define CLOUD_FAILOVER_THRESHOLD 2       // 主用连续失败 2 次自动切入备用 Google Cloud
#define CLOUD_PROBE_BACK_MS      180000  // 切入备用后每 3 分钟探测一次主用 /health，恢复后自动切回

// 节流参数(兼顾 CloudBase 免费额度、4G 省流与 App 在线判定 180s)
#define CLOUD_HEARTBEAT_MS  60000   // 设备心跳间隔(60秒; 服务端在线阈值=180秒)
#define CLOUD_UPLOAD_MS     5000    // 目标批量上报间隔(5秒; 无目标时不发请求)
#define GPS_POLL_MS         3000    // GPS 坐标轮询间隔(3秒)
#define GPS_MOVE_TRIGGER_M  25.0f   // 侦测器移动超过 25 米立即触发一次位置心跳
