# RID 随身侦测验证机 · 自用手搓指南

> 目的：用最低成本（≈ 60 元）跑通"ESP32 抓 RID 广播 → 手机小程序地图显示"完整链路，确认可行后再投入方案 B（认证、量产、双端 App）。

---

## 1. 物料清单（验证机 BOM）

| 物料 | 规格 | 数量 | 估价 |
|---|---|---|---|
| ESP32-S3 开发板 | DevKitC-1 / 合宙 S3（带 USB-C、8MB Flash） | 1 | ¥35–60 |
| USB-C 数据线 | 数据线（非纯充电线） | 1 | ¥5 |
| **总计** | | | **≈ ¥40–65** |

可选（后续上 500m 性能时再加）：
- IPEX/SMA 转接线 + 2.4G 全向天线 3–6dBi：¥10–30
- 1000mAh 锂电池 + 充放电模块：¥15–25
- 备用 ESP32-S3 刷 ArduRemoteID 当 RID 广播源（自测用）：¥35–60

不需要电烙铁、不需要外壳，**开发板裸板即可跑**。

---

## 2. 一分钟接线

没有外部接线——开发板通过 USB-C 给电 + 调试。

```
USB-C 数据线 ←→ 电脑（开发/刷固件 + 串口监视器）
USB-C 数据线 ←→ 充电宝（脱机运行）
```

---

## 3. 刷固件（PlatformIO）

> 前提：电脑已装 [VS Code](https://code.visualstudio.com/) + [PlatformIO 扩展](https://platformio.org/install/ide?install=vscode)。

1. 用 VS Code 打开 `firmware/` 目录；
2. 编辑 `platformio.ini`，确认 `board = esp32-s3-devkitc-1` 与你的开发板匹配（合宙 S3 改为 `lolin_s3_mini` 等）；
3. 第一次构建 PlatformIO 会自动从 GitHub 拉取依赖（NimBLE-Arduino、opendroneid 核心库），需外网；
4. 连接 ESP32-S3 → 点击底部状态栏 **→ Upload** 烧录；
5. 烧录完后点击 **Serial Monitor**（115200 波特率），应能看到：
   ```
   === RID 侦测验证机 ===
   [ble-uart] 广播已启动: RID-Probe
   [wifi] 混杂抓包已启动
   ```

> Arduino IDE 用户：也支持。安装 ESP32 core（3.0+）后，库管理器装 NimBLE-Arduino（h2zero）和 opendroneid 核心库（GitHub URL：https://github.com/opendroneid/opendroneid-core-c ），把 `src/*.cpp` 和 `src/*.h` 复制到 sketch 同目录即可。

---

## 4. 导入小程序（微信开发者工具）

1. 安装 [微信开发者工具](https://developers.weixin.qq.com/miniprogram/dev/devtools/download.html)；
2. 导入项目 → 项目目录选 `miniprogram/`，AppID 选**测试号**（先不上线）；
3. 工具栏 **真机调试**（手机扫码预览）；
4. 手机首次打开会弹"蓝牙权限"和"位置权限"，必须都允许。

---

## 5. 自测三步走

### Step A：纯软件自测（不需要硬件）
- 微信开发者工具打开"侦测"页 → 把右上角**模拟数据**拨到 ON；
- 切换到"地图"页：应能看到 3 个红点（无人机）+ 蓝点（飞手）+ 绿点（自己）在自己周围飞行。
- 目的：确认小程序 UI / 地图 / 数据流能跑通。

### Step B：硬件 + 无信源自测
- 验证机通电，蓝牙名为 `RID-Probe`；
- 小程序"侦测"页 → "搜索设备" → 点击 `RID-Probe` → 连接；
- 没真实信源时，串口监视器每 4 秒会切换 BLE/WiFi 相位；小程序目标列表会保持为空，这是正常的。

### Step C：硬件 + 真实/模拟信源
两种方式让验证机能"听到" RID 广播：

1. **用大疆等合规无人机**（Mavic 3、Air 3、Mini 4 Pro 等）在你附近飞 100m 内，串口会吐出 JSON 行；
2. **用另一块 ESP32 刷 ArduRemoteID** 当广播源：
   ```
   git clone https://github.com/ArduPilot/ArduRemoteID
   # 按其说明为 ESP32-S3 编译并烧录
   ```
   然后给电让它 1Hz 广播，验证机就能在 1.0–1.5 m 内稳定收到。

---

## 6. 数据协议

设备按行输出 JSON（每行一条），手机端按 \n 拆行解析：

```jsonc
// 目标数据
{"t":"d","mac":"aabbccddeeff","rssi":-58,"id":"DJI-1234ABCDEF",
 "lat":31.23041,"lon":121.47370,"alt":120.5,"spd":8.4,"dir":270,
 "op_lat":31.2310,"op_lon":121.4740,"op_alt":0,"src":"ble","ts":1690000000}

// 状态/自检
{"t":"s","state":"scan","ch":6,"rssi":0,"uptime":1234}
```

手机端下行（可选）：
```jsonc
{"cmd":"status"}   // 请求设备返回一次状态行
```

---

## 7. 已知限制（v1 / 验证机）

- **500m 距离**：板载天线在城市大约 100–300m。验证机阶段够用；要稳定 500m 须外接 3–6dBi SMA 天线，500m 视距可达。
- **WiFi NAN 解码**：固件中已实现启发式解析（在 NAN 帧内搜索 ODID 消息头），**BLE 路径（0xFFFA）是稳定可靠的；WiFi 路径建议用真实大疆飞机验证后再调优**（可用 Wireshark 抓包对照）。
- **数据安全**：侦测到的位置属于敏感数据，验证机阶段建议只在本地存储，不上云。
- **合规**：正式商用前需要过 SRRC 型号核准（设备发射 BLE 给手机），并确认用途合规（见最初讨论）。

---

## 8. 文件结构

```
rid-detector/
├── firmware/                # ESP32 验证机固件 (PlatformIO)
│   ├── platformio.ini
│   └── src/
│       ├── config.h         # 配置（天线、阈值、缓存）
│       ├── rid_targets.h    # 目标缓存 + JSON 序列化
│       ├── ble_uart.h/.cpp  # BLE UART 服务（手机订阅）
│       ├── scanner.h/.cpp   # BLE 扫描 + WiFi 混杂抓包 + 解码
│       └── main.cpp         # 相位调度
├── miniprogram/             # 微信小程序（手机平台）
│   ├── app.js / app.json / app.wxss
│   ├── utils/ble.js
│   ├── utils/protocol.js
│   ├── pages/index/         # 侦测页（连接 + 列表）
│   ├── pages/map/           # 地图页
│   └── images/              # 生成好的标记图标
├── scripts/gen_icons.py     # 图标生成脚本
└── README.md                # ← 本文件
```

---

## 9. 下一步

- 验证机跑通 → 申请 SRRC 型号核准（设备 BLE 发射）
- 转 Flutter/原生 App（持续后台 + 系统告警）
- 引入外接天线、量产外壳
- 上云（多机协同 / 历史回放）
