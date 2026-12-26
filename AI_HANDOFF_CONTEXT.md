# RID Detect（原 FindRID）4G + GPS 无人机远程识别侦测器 · 完整上下文与开发历程交接文档

> **用途说明**：本文档专为跨 AI / 跨会话无缝交接上下文而编写，汇总了项目定位、目录结构、硬件定型与接线规范、主备双云及 App 架构、V1/V2 3D 打印外壳定型参数，以及自 `2026-11-25` 起至 `2026-12-26` 的完整研发历程与当前待办。

---

## 1. 项目概览与品牌定型

- **项目名称**：**RID Detect**（早期原型曾命名 `FindRID`，于 `2026-11-29` 统一更名为 `RID Detect`）
- **核心目标**：研制便携式无人机 Remote ID（远程识别）侦测器，支持 **WiFi NAN** 与 **BLE (OpenDroneID / 0xFFFA)** 双协议抓包解码（兼容 **ASTM F3411** 与国标 **GB46750**），并通过 **蓝牙 BLE UART（近场直连）+ 4G Cat.1 + GPS（远程实时态势回传）** 同步至手机端 App 实时地图展示、轨迹追踪与语音播报。
- **核心技术栈**：
  - **硬件主控**：`LILYGO T-Display-S3 Touch`（代号 `H589`，ESP32-S3，170×320 横屏触控）
  - **4G + GPS 二合一模组**：银尔达 `M800ZG`（移远 `EG800Z-CN` AT 固件，支持 `3.3V–4.2V` 直接锂电池供电）
  - **固件开发**：Arduino Framework / PlatformIO (`firmware-4g/` 与硬件测试工程 `m800zg-test/`)
  - **移动端 App**：Android Jetpack Compose + Material 3 + Kotlin (`findrid-android/`)
  - **主备双云后端**：
    - 主用：腾讯云 **CloudBase** HTTP 云函数 + PostgreSQL PL/pgSQL (`cloud-rid-api/`)
    - 备用：Google Cloud **GCP** Ubuntu 24.04 + Python3 + SQLite WAL 中继服务 (`gcp-rid-server/`)
  - **3D 打印结构设计**：纯本地离线可调 Three.js 网页设计器与 STL 导出器 (`3d-shell-preview/index.html`)

---

## 2. 仓库目录结构（接手 AI 必读）

> **重要区分**：`RID源/` 为**第一代纯本地蓝牙+微信小程序旧版参考工程**；当前实际开发与最新代码位于根目录的以下模块中，请勿误改 `RID源/`。

| 目录 / 文件 | 作用与状态 | 说明 |
|---|---|---|
| `AI_HANDOFF_CONTEXT.md` | **本交接文档** | 项目总览、架构、开发历程与给接手 AI 的上下文索引 |
| `PROJECT-PLAN.md` | **早期阶段规划（2026-11-25）** | 记录初版 BOM 选型与阶段划分，部分细节已在后续迭代更新，以本文档与各源码为准 |
| `firmware-4g/` | **双目标 4G+GPS 侦测器固件** | `env:esp32s3-v2`（**V2.0.0-4G 主力**：ESP32-S3-N16R8 + M280 2.8" 竖屏 + 双键双灯 + MLT-8530 + M800ZG）与 `env:t-display-s3`（V1.0.0-4G H589），双目标零警告编译通过 |
| `m800zg-test/` | **硬件串口联调测试固件** | 用于裸机验证 `H589` ↔ `M800ZG` 串口通信（115200/9600 自动探测）、SIM/CSQ/REG 与 GPS 搜星 |
| `findrid-android/` | **Android 端源码工程** | `com.findrid.app` (`v1.0.0`)，应用显示名 `RID Detect`；支持 BLE 直连 + 主备双云自动切换 + 绑定过滤 + TTS 播报 |
| `RID-Detect-v1.0.0-debug.apk` | **最新 Android APK（2026-11-29）** | 品牌更名 `RID Detect` 并集成主备双云与 BLE 下发配置后的最新测试安装包 |
| `FindRID-v1.0.0-debug.apk` | 历史测试 APK（更名前） | 早期更名前生成的安装包，保留作对照 |
| `cloud-rid-api/` | **腾讯云 CloudBase 后端源码** | `index.js`（Node.js 事件函数 + HTTP 访问服务，调用 PostgreSQL `/rpc/*` 函数） |
| `gcp-rid-server/` | **GCP 备用中继服务端** | `server.py`（零依赖 Python3 + SQLite WAL）、`deploy_findrid.py`、`test_server.py`、`make_installer.py` |
| `v2-carrier-design/` | **V2 二代载板最终可下单设计包** | 含最终已下单 2 层核心板载板 `RID-Detect-V2-CoreBoard_最终可下单版.epro2`、`BOM_JLCPCB_V2_CoreBoard.csv`、`NETLIST_V2_CoreBoard.md`、潮鹰科技透明 Logo 及早期 `WROOM-1U` 直贴方案对照 |
| `v2-3d-shell/` | **V2 掌机 3D 打印外壳 v2.2 生产包** | 含 `RID-Detect-V2-Front.stl/.step`（`21.02 cm³`）与 `RID-Detect-V2-Back.stl/.step`（`40.64 cm³`），整套 `61.65 cm³` 命中嘉立创免费区间、0 干涉验证 + CadQuery 生成/渲染脚本 |
| `3d-shell-preview/` | **3D 外壳交互预览器** | 含 V2 爆炸视图离线交互预览 `v2-handheld.html` 与 V1 外壳设计器 v6 `index.html` |
| `docs/` | **图表与实物参考资料** | 含 V1 实物对照接线线路图 `rid_detect_wiring_diagram.png/.md`、Logo 预览 `rid_detect_logo_preview.png/.md` 及 `hardware_refs/` 10 张硬件实物参考图 |
| `RID源/` 与 `RID源.7z` | **老版第一代参考工程（只读参考）** | 包含老版纯蓝牙固件 `V0.9.4(3)`、微信小程序 `0.6.2(6)`、`产品说明书-V1.md`、历史外壳脚本 `3d-shell/` 及固件/小程序 Changelog |
| `新版RID​.mp4` / `新版RID​2.mp4` | **对标产品参考视频** | 本次复刻项目对标的硬件外观、屏幕 UI 与 App 交互参考视频 |

---

## 3. 完整开发历程时间线（2026-11-25 至 2026-12-05）

### 阶段一：需求拆解与旧版资产盘点（2026-11-25）
1. 解析 `新版RID.mp4` / `新版RID2.mp4` 及老版项目 `RID源/`：确认可复用老版 `V0.9.4(3)` 中的 **ASTM F3411 + GB46750 解码、抗虚警校验、60+ 机型 `pmc_db` 映射、电池滤波、设备 SN 体系**。
2. 确定新版核心增量：主控采用 `LILYGO T-Display-S3 Touch (H589)`，新增银尔达 `M800ZG` 4G+GPS 二合一模组，实现无手机蓝牙距离限制的远程态势回传。
3. 完成电源与电流评估：放弃易引起大电流压降重启的单节 `802050 (800mAh)` 作为最终主电池（仅作桌面调试），定型 **`5000mAh` 1C 3.7V 带保护板锂电池（过流 ≥3A）**；用户明确对 H589 背面 `0Ω` 天线电阻改焊持保留意见（暂不强求改焊）。
4. 编写硬件联调测试工程 `m800zg-test/`，创建 `PROJECT-PLAN.md` 并启动全栈推进。

### 阶段二：Android 端 `RID Detect` 原型构建与编译（2026-11-26）
1. 基于老版小程序逻辑与视频参考界面，从零创建 Jetpack Compose Android 工程 `findrid-android/`：
   - 双模数据接入：保留本地 **BLE UART (`BleManager.kt`)**，同时新增 **4G 云端轮询 / WebSocket (`CloudClient.kt`)**。
   - 地图与侦测交互：原生 Canvas 矢量雷达与瓦片地图、航迹回放 (`MapCanvas.kt`)、设备绑定管理 (`ReceiverTab.kt`)、实时无人机列表 (`DroneTab.kt`)、历史架次 (`RecordsTab.kt`)、设置与白名单 (`SettingsTab.kt`)、语音告警播报 (`TtsHelper.kt`)。
2. 解决 Windows 中文路径导致 Gradle 构建限制问题，成功输出首个调试 APK。

### 阶段三：CloudBase 主云对接与主备双云容灾架构（2026-11-26 ～ 2026-11-29）
1. 对接用户腾讯云 CloudBase 环境 `<YOUR_CLOUDBASE_ENV_ID>`（`https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api`），分析后端 `cloud-rid-api/index.js`（事件函数 + HTTP 访问服务 + PostgreSQL `/rpc/*`）。
2. 完成 `firmware-4g/` 与 `findrid-android/` 的**设备绑定过滤**与**蓝牙配置透传**：
   - App 支持“严格绑定过滤”，只显示用户绑定的接收机 SN 推送的无人机信号，防止多台设备互相干扰。
   - 蓝牙连接后 App 可自动向 ESP32 下发 `{"cmd":"cloudcfg",...}`，写入 NVS，使设备后续脱离手机蓝牙也能直接走 4G 上报。
3. 部署 **Google Cloud (GCP) 备用服务端** (`gcp-rid-server/server.py`) 至固定公网 IP **`<YOUR_GCP_SERVER_IP>`**（`us-west1`，Ubuntu 24.04，`systemd` 守护监听 `80` 与 `8080` 端口），接口格式与 CloudBase 完全兼容（`/api/health`、`/api/auth/login`、`/api/devices/<sn>/heartbeat`、`/api/rid/upload`、`/api/map/snapshot`、`/api/records`、`/api/track`）。
4. 在固件 (`modem_m800.cpp`) 与 Android App (`CloudClient.kt`) 实现**主备双云自动故障转移**：
   - 默认主用国内 CloudBase；主用连续失败 `CLOUD_FAILOVER_THRESHOLD`（2 次）后自动切入 GCP `http://<YOUR_GCP_SERVER_IP>/api`；
   - 切入备用后每 3 分钟（`CLOUD_PROBE_BACK_MS = 180000`）探测一次主用 `/health`，恢复后自动切回。

### 阶段四：品牌统一为 `RID Detect` 与 Logo 视觉定稿（2026-11-29）
1. 根据用户设计的词标与反馈，将项目品牌名、固件开发者标识（`FW_DEVELOPER "RID Detect"`）、Android 应用名称（`strings.xml`：`RID Detect`）与输出 APK（`RID-Detect-v1.0.0-debug.apk`）统一为 **RID Detect**。
2. 保留 Android 原无人机雷达桌面图标样式，同时为 3D 外壳正面板提取矢量字形轮廓，加入 `方案 A` 紧凑字距凹刻 Logo（预览图见 `docs/rid_detect_logo_preview.png`）。

### 阶段五：3D 打印外壳 v6 多轮迭代、测试片实测与定稿（2026-11-26 ～ 2026-12-02）
1. **结构范式重构（v6）**：针对用户指出的“浮空悬臂打印报错”“零件如何固定”“正面朝上无法焊接”等痛点，彻底改为：
   - **前主壳正面朝下平贴热床打印（0 悬空）**，内置 H589 / M800ZG / GPS 陶瓷天线 / 自锁开关 / MH-FMG 蜂鸣器 / 5000mAh 电池全套限位卡槽；组装时器件直接落入前壳槽内、焊盘朝天焊接，拆后盖不扯线。
   - **后底盖为平板压紧盖**（`2.8 mm` 厚），带定位止口与向上防按压顶紧柱，锁 4 颗 M2.5 螺丝后双向夹紧全部内部器件。
2. **关键结构精调**：
   - 取消无用外部顶盖双按键；新增 H589 完整黑玻璃 R 角开窗（`55.4 × 32.0 mm, R6.5`）、屏幕区独立减薄 `1.5 mm`、右外廓边距 `5.5 mm`、Type-C 口抗推加强筋、顶部左上角 `Ø6.5 mm` SMA 全圆穿孔 + 内壁 `8.3 mm` 六角螺母防转沉槽（该处总壁厚 `4.6 mm`）。
   - 优化网页 UI 为三标签页（`📐 壳体与视图` / `🔧 器件与开孔` / `🧪 省料测试片`），新增参数本地保存与 4 个 5 分钟省料测试片一键导出 STL（屏幕/Type-C、开关/LED、SMA/六角槽、M800/GPS/蜂鸣器三槽尺）。
3. **测试片实测与参数校准（2026-12-01 ～ 2026-12-02）**：
   - 用户实际打印 4 份测试片并反馈尺寸；随后于 `2026-12-02` 导入经 Gemini 修复校验的最终参数写入 `3d-shell-preview/index.html`（核心尺寸：`box_w=122, box_d=116, box_h=22.0, wall=2.4, corner_r=6.0`；详细见第 6 节）。

### 阶段六：硬件接线精简与线路图绘制（2026-12-01 ～ 2026-12-02）
1. 明确最简接线策略：**蜂鸣器可按需保留（GPIO1），M800ZG RST (GPIO11) 作为保留可选脚可不接（4 线即可跑通串口）**，电池确认**无插头、仅红黑两根裸线**。
2. 绘制整机高对比矢量接线线路图 `docs/rid_detect_wiring_diagram.png` 与防短路焊接步骤说明 `docs/rid_detect_wiring_diagram.md`。

### 阶段七：V1 排针核对重构与 V2 免焊载板架构定型（2026-12-09 ～ 2026-12-19）
1. **V1 接线图实物化升级（2026-12-09）**：对照 `LILYGO T-Display-S3` 官方背面图重绘 `docs/rid_detect_wiring_diagram.png`，明确 `P2` 在左、`P1` 在右、跳过 `NC`/禁接 `+5V`、底部左侧 2P 白色电池座极性防反接。
2. **V1 手焊痛点复盘与产品路线切换**：剪除 `H589` 预焊排针后人工飞线焊接失败率高、效率低，且原 `H589` 原生触屏体验差、无原生外置天线直连；决定转向 **V2 免飞线一体化载板方案**（`85%` 单兵手持看屏+联动 App，`15%` 固定站/车载多节点）。
3. **V2 核心方案定型与资料输出（`v2-carrier-design/`）**：
   - 主控升级为乐鑫原厂 **`ESP32-S3-WROOM-1U-N16R8`** 裸模组（嘉立创 SMT 直贴，原生 `IPEX-1` 外置天线座，免改 `0Ω` 电阻，无 `AMS1117` 压差痛点）；
   - 屏幕升级为 **`M280-240320-RGB-8-V1.0` 2.8 寸 IPS 无触摸竖屏**（`51.00 × 81.20 mm`，4×M3 `45.00 × 75.20 mm`，`J1 1×8P` 穿透直插载板背面排母）+ 3 颗物理侧按键；
   - 复用库存：3 块实测 **`68.0 × 55.0 × 9.0 mm`** 裸线 `5000mAh` 电池（载板并联 `KF250-2P` 免焊弹簧端子 + `PH2.0-2P` 备用座）、2 块 `M800ZG`（确认上排 `8P` 有效 + 下排右下 `4P` 调试避空槽，单排直插无公差干涉）；
   - 输出 [V2-HARDWARE-SPEC.md](v2-carrier-design/V2-HARDWARE-SPEC.md)、[v2_layout_preview.png](v2-carrier-design/v2_layout_preview.png)、[BOM_JLCPCB_V2.csv](v2-carrier-design/BOM_JLCPCB_V2.csv)、[NETLIST_V2.md](v2-carrier-design/NETLIST_V2.md)（形态 ① `82 × 145 × 27 mm` 首选，通用载板 `74 × 82 mm` 未来可无缝迁入形态 ② 方宽盒；单 `Type-C` 直出载板左侧边保持全机 0 飞线）。

### 阶段八：V2-CoreBoard 省钱版定型下单、3D 外壳 v2.2 与 V2 固件编译落地（2026-12-23 ～ 2026-12-26）
1. **低成本 2 层载板定型与嘉立创下单（`RID-Detect-V2-CoreBoard_最终可下单版.epro2`）**：
   - 将 4 层板 + `WROOM-1U` 直贴方案优化为 **2 层 `74.0 × 98.0 mm` 经济型单面 SMT 载板**，背面通过双排 `2.54mm 1×22P` 排母直插成品 `ESP32-S3-N16R8` 核心板；供电采用 `TP4056` 1A 线性充电 + `D3/Q3` 负载路径分享 + `SY8089` 3.33V 降压，取消昂贵扩展库器件并集成潮鹰科技正反丝印 Logo。
   - 已在嘉立创完成 PCB + TOP 单面 SMT 贴片下单付款（¥112.55，`U2 TP4056` 与 4 颗 LED 极性已实物 3D 复核无误），其余插件与物料（`L1`、`BZ1 MLT-8530`、`7×7` 6P 开关及键帽、`1×8P`/`1×22P` 排母、`CN1 KF250-3.5-2P`、`470uF` 电容、`M280-240320-RGB-8-V1.0` 屏幕、`ESP32-S3-N16R8` 核心板、2.4G 外置天线与 4G FPC 天线）全部采购完成（仅余 `M3×25mm` 螺丝待补）。
2. **V2 3D 打印外壳 v2.2 建模与 0 干涉验证（`v2-3d-shell/`）**：
   - 使用 CadQuery 生成水密单实体前壳 `RID-Detect-V2-Front.stl/.step`（`79.40 × 99.80 × 17.40 mm`，`21.02 cm³`）与后壳 `RID-Detect-V2-Back.stl/.step`（`79.40 × 99.80 × 29.40 mm`，`40.64 cm³`），整套 `61.65 cm³` 完整落入嘉立创免费打样区间（`≤100mm` 且 `≤70 cm³`）。
   - 经 OpenCASCADE 3D 布尔碰撞审计，16 个物理器件及电池 `+0.5mm` 鼓包余量与前后壳接缝均为 **`0.00 mm³` 干涉**；同步生成离线交互爆炸图 `3d-shell-preview/v2-handheld.html`，并已上传嘉立创 3D 打印核价验证。
3. **V2 固件 `env:esp32s3-v2` 实现与双目标编译验证（`firmware-4g/`）**：
   - 新增 PlatformIO 环境 `[env:esp32s3-v2]`（`espressif32@6.9.0`，16MB Flash `default_16MB.csv`，`qio_opi`，`-DRID_HW_V2=1`），精准对齐最终载板引脚：LCD 4 线 SPI (`DC=9, CS=10, MOSI=11, SCK=12, BLK=13, RST=14`)、`M800ZG` (`TX=17, RX=18, RST=16` 支持连续失败硬复位)、`K1(PAGE)=4`、`K2(MUTE)=5`、`LED_K1(白)=6`、`LED_K2(红)=15`、`BZ1(MLT-8530 2.7kHz 无源 PWM)=7`、`BAT_ADC=1`（并修复 `batteryPercent` 低压无符号下溢隐患）。
   - 完成 `240×320` 竖屏 3 页 UI（待机雷达+4G/GPS 卡片、无人机目标详情+超限闪烁横幅、设备/4G/GPS 诊断页）、K1/K2 短长按交互与双状态灯非阻塞状态机；新增 `scripts/fix_map_path.py` 根治 Windows 中文路径链接器 `.map` 报错。
   - 双目标验证全部通过：`esp32s3-v2`（RAM `19.8%` / Flash `24.3%`，0 报错 0 警告）与 `t-display-s3`（RAM `20.4%` / Flash `24.7%`，0 报错零回归）。

---

## 4. 硬件 BOM 与最新接线规范（以 `config.h` 与线路图为准）

### 4.1 硬件清单与实测尺寸

| 器件 | 型号 / 规格 | 实测 / 设计尺寸 (mm) | 备注 |
|---|---|---|---|
| 主控与屏幕 | LILYGO T-Display-S3 Touch (`H589`) | `62.5 × 32.0 × 12.0`（含排针高） | 横版显示；黑玻璃窗 `55.4 × 32.0 (R6.5)`；屏幕右侧到 Type-C 缘 `5.5 mm` |
| 4G + GPS 模组 | 银尔达 `M800ZG`（移远 `EG800Z-CN` AT） | `25.0 × 25.0 × 14.0`（外壳槽位预留） | 供电范围 `3.3V–4.2V`，**严禁接 5V** |
| GPS 陶瓷天线 | 外接有源/陶瓷天线 | `25.0 × 25.0 × 6.0` | 置于前壳左上角槽 |
| 4G SMA 天线孔 | 全圆穿孔 + 内六角沉槽 | `Ø6.5` 孔 / 对边 `8.3` 六角 / 总壁厚 `4.6` | 位于顶壁左上角 (`sma_x=-39.0`) |
| 电源总开关 | 三段式自锁开关（两侧各 7mm 焊片） | 底座 `7.8 × 11.0 × 5.5`，穿孔 `Ø7.0`，帽 `Ø4.0` | 串接在电池正极总干路（`VCC_SW`） |
| 有源蜂鸣器 | `MH-FMG` 高电平触发（撕除白膜） | `32.0 × 13.1 × 13.0` | 前壳带 `3×3` 出音孔（单孔 `Ø1.8`） |
| 主电池 | `5000mAh` 1C 3.7V 带保护板（裸线无插头） | `65.0 × 55.0 × 9.5` | 待到货实测厚度微调外壳并出最终 STL |

### 4.2 引脚连接与供电拓扑

- **电池与总开关（裸线防短路方案）**：
  - 电池 **红线（+）** → 自锁开关 **触点 A**
  - 自锁开关 **触点 B（开关后总线 `VCC_SW`, 3.3–4.2V 粗线）** → 同时分接至：
    1. `H589` 背面 **`BAT+`** 焊盘（用于给 H589 供电并通过 H589 Type-C 给电池充电，充电时需打开总开关）
    2. `M800ZG` **`VIN`**（**严禁接 H589 的 5V 引脚**）
  - 电池 **黑线（-）** → 直焊至 `H589` **`BAT- / GND`** 焊盘
- **共地原则（一孔一线免并线）**：
  - 电池黑线、`M800ZG GND`、蜂鸣器 `GND` 分别单独焊在 `H589` 不同的 `GND` / `BAT-` 焊盘上。
- **串口与外设信号线**（`firmware-4g/src/config.h`）：
  - `H589 GPIO12 (TX1)` → `M800ZG RXD`
  - `H589 GPIO13 (RX1)` ← `M800ZG TXD`
  - `H589 GPIO11` → `M800ZG RST`（保留引脚，极简接线可暂不接）
  - `H589 GPIO1` → `MH-FMG I/O`（已避开与 USB D- 冲突的 `GPIO19`）
  - `H589 3V (3.3V)` → `MH-FMG VCC`
- **安全焊接顺序**：
  1. 先用绝缘胶带封住电池裸露红黑线头；
  2. 先焊接所有信号线、蜂鸣器、`M800ZG` 与开关引线，用万用表测量通断确认无短路；
  3. **最后再焊电池黑线（`BAT-`）与红线（开关触点 A）**；
  4. **必须先接好 4G 天线、GPS 天线并插稳 SIM 卡，再按下开关上电**（防射频空载损坏或搜网失败）。

---

## 5. 软件与双云架构关键规范

### 5.1 固件内部任务与协议 (`firmware-4g/`)
- **BLE 设备广播名**：`RID-Probe`（支持多个接收机以各自 SN 区分）
- **射频分时调度**（ESP32-S3 单 2.4G 射频）：`WIFI_PHASE_MS = 4000` / `BLE_PHASE_MS = 4000`，WiFi 信道轮换 `400 ms`，上报阈值 `-100 dBm`，最大缓存 `MAX_TARGETS = 8`，超时 `60 s`。
- **BLE UART & 串口 JSON 指令/上报**：
  - 状态行：`{"t":"s","sn":...,"state":"scan"|"wifi","ch":...,"uptime":...,"bat":...,"sat":...,"csq4g":...,"cloud":true|false,"lat":...,"lon":...}`
  - 下行校时：`{"cmd":"time","ts":<UnixMs>}`
  - 下行云端配置（写入 NVS 持久化）：`{"cmd":"cloudcfg","url":"...","url2":"...","user":"...","pass":"..."}`
- **4G 上报节流**（`config.h`）：心跳间隔 `60 s`（服务端在线判定阈值 `180 s`），目标上传间隔 `5 s`（无目标不发请求），GPS 轮询 `3 s`，侦测器位移超过 `25 m` 立即触发位置心跳。
- **坐标系约定**：
  - 硬件 GNSS 与 RID 广播源（ASTM F3411 / GB46750）原生为 **WGS-84**；
  - `modem_m800.cpp` 内置 `coordWgs84ToGcj02` 纠偏函数与 CloudBase 对接，Android App `CloudClient.kt` 在轮询 `/map/snapshot`、`/records`、`/track` 时会按需将 GCJ-02 还原为 WGS-84。

### 5.2 主备双云端点与 API 一致性
- **主用 CloudBase**：`https://<YOUR_CLOUDBASE_ENV_DOMAIN>/api`
  - 源码位于 `cloud-rid-api/index.js`，底层通过 `/v1/rdb/rest/rpc/<func>` 调用 PostgreSQL PL/pgSQL，采用 `pbkdf2_sha256` 密码哈希与 5 级角色权限 (`superadmin` ~ `user`)。
- **备用 GCP 服务器**：`http://<YOUR_GCP_SERVER_IP>/api`（同时监听 `80` 和 `8080` 端口）
  - 源码位于 `gcp-rid-server/server.py`（Python3 + SQLite WAL），`deploy_findrid.py` 用于一键部署 `systemd` 服务 `findrid.service` 到 `/opt/findrid/`。
- **核心兼容路由**：
  - `GET /api/health`
  - `POST /api/auth/login`、`POST /api/auth/register`
  - `POST /api/devices/<sn>/heartbeat`、`GET/POST /api/devices`、`PUT/DELETE /api/devices/<sn>`
  - `POST /api/rid/upload`
  - `GET /api/map/snapshot`、`GET /api/records`、`GET /api/track`

---

## 6. 3D 外壳设计器 v6 最新定型参数（`3d-shell-preview/index.html`）

- **唯一真源**：`3d-shell-preview/index.html`（`DEFAULT_CFG`，版本标记 `STORAGE_KEY = "riddetect_shell_cfg_v6_2"`）。
- **核心尺寸快照（单位：mm）**：
  - 整机外包络：`box_w = 122`, `box_d = 116`, `box_h = 22.0`, `wall = 2.4`, `corner_r = 6.0`
  - 分体面：`split_z = 4.0`（后盖平板 `back_plate_h = 2.8`，前主壳 `4 ~ 22 mm`）
  - 配合公差与螺丝：`cradle_tol = 0.35`, `cradle_wall = 2.0`, `cradle_depth = 5.0`, `lip_gap = 0.25`, `screw_hole_r = 1.45`, `boss_hole_r = 1.1`
  - H589：`62.5 × 32.0 × 12.0` @ `(26.8, 24.8)`，窗 `55.4 × 32.0 R6.5`，屏幕壁厚 `scr_wall = 1.5`，玻璃内缩 `0.6`，`scr_to_usbc = 5.5`，Type-C 孔 `10.5 × 4.4 (R3.0)`，`usbc_offset_z = 5.0`
  - M800ZG：`25.0 × 25.0 × 14.0` @ `(43.5, -32.0)`
  - GPS 天线：`25.0 × 25.0 × 6.0` @ `(-24.5, 29.0)`
  - 自锁开关：`7.8 × 11.0 × 5.5` @ `(-52.35, -20.0)`，`sw_collar_dia = 7.0`, `sw_btn_dia = 4.0`, `sw_lug_len = 7.0`
  - 蜂鸣器：`32.0 × 13.1 × 13.0` @ `(42.2, -5.5)`，`3×3` 出音孔（`r=0.9`, `pitch=3.0`, `dx=-7.0`）
  - 5000mAh 电池：`65.0 × 55.0 × 9.5` @ `(-11.1, -24.0)`
  - SMA 孔：`(-39.0, Z=11.0)`, `sma_dia=6.5`, 六角螺母卡槽 `8.3`, 总壁厚 `4.6`
  - 正面凹刻 Logo：`RID Detect`（`include_logo=true`, `logo_depth=0.8`, `logo_w=54.0`, `(4.0, -30.0)`）

---

## 7. 当前进度与待办清单

### 已完成
- [x] 老版源码拆解与 F3411/GB46750 协议复用规划
- [x] `m800zg-test` 串口/4G/GPS 联调测试固件
- [x] `firmware-4g` 主固件双硬件目标支持：`env:esp32s3-v2`（V2.0.0-4G 2.8" 竖屏 + 双键双灯 + 2.7kHz 无源蜂鸣器 + M800ZG 硬复位）与 `env:t-display-s3`（V1.0.0-4G H589），双目标编译验证通过
- [x] `findrid-android` Kotlin/Compose App（BLE + 双云自动故障转移 + 绑定过滤 + 地图/轨迹/TTS）及 APK 构建（`RID-Detect-v1.0.0-debug.apk`）
- [x] CloudBase 主端对接与 GCP (`<YOUR_GCP_SERVER_IP>`) 备用中继部署上线
- [x] V2-CoreBoard 2 层经济型载板定型与嘉立创 PCB+SMT 下单（`v2-carrier-design/RID-Detect-V2-CoreBoard_最终可下单版.epro2`）
- [x] V2 掌机 3D 外壳 v2.2 生成、0 干涉验证与嘉立创 3D 打印核验（`v2-3d-shell/` + `3d-shell-preview/v2-handheld.html`）
- [x] V1 整机接线图与裸线电池焊接规范（`docs/rid_detect_wiring_diagram.png/.md`）

### 待用户实操 / 后续推进
- [ ] **补购螺丝**：采购 `M3×25mm` 圆柱头内六角螺丝（10 颗装）与对应 4 颗螺母（供 V2 外壳前后盖紧固）。
- [ ] **V2 到货手焊与整机联调**：载板与物料到货后，手焊 `L1`、`BZ1`、`C1`、`SW_PWR`、`K1/K2`、`J_LCD`、`J_M800`、`J_S3L/R`、`CN1`，双击 `firmware-4g/flash-v2.bat` 烧录 `esp32s3-v2` 并实测屏幕色序（若红蓝反转将 `platformio.ini` 的 `TFT_RGB` 改 `TFT_BGR`）、按键/双灯/蜂鸣器、4G 上报与 GPS 定位。

---

## 8. 给接手 AI 的工作约定与注意事项

1. **构建与环境注意**：
   - `findrid-android/` 编译时不要把源码放在含非 ASCII 的深层临时报错路径，注意 `local.properties` 指向本机 Android SDK（`D:\Android\sdk`）；本压缩包已剔除 `app/build/` 与 `.gradle/` 构建缓存，重新打开 Android Studio 或运行 `./gradlew assembleDebug` 即可重建。
   - `firmware-4g/` 与 `m800zg-test/` 使用 PlatformIO，依赖库 `U8g2_for_TFT_eSPI`、`opendroneid`、`gb46750` 已内置于 `lib/`，可在无外网或有外网环境下更快编译。
2. **避免踩坑**：
   - 切勿让 `M800ZG VIN` 接 `H589 5V`（耐压超标），且 `GPIO19` 已为 USB D- 占用，蜂鸣器只能使用 `GPIO1`。
   - 3D 外壳所有坐标计算、减薄区与导出逻辑均已在 `3d-shell-preview/index.html` 自洽，请勿随意改动既有默认测试过的参数（尤其是 `scr_to_usbc`、`sw_x/y`、`sma_z`、`bat_x/y`）。
   - 修改固件配置字段或后端 JSON 协议时，需同步核对 `firmware-4g/src/modem_m800.cpp`、`cloud-rid-api/index.js`、`gcp-rid-server/server.py` 与 `findrid-android/.../CloudClient.kt`。
