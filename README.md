# RID Detect（原 FindRID）4G + GPS 无人机远程识别侦测器

便携式无人机 Remote ID（ASTM F3411 / GB46750）侦测设备全栈工程，包含 ESP32-S3 4G+GPS 固件、Android 移动端 App、CloudBase / GCP 主备双云后端与 3D 打印外壳设计器。

> **安全说明**：本目录为 **GitHub 上传前脱敏独立备份**，已将全部云端环境域名/ID、公网服务器 IP、默认认证账号密码与小程序 AppID 替换为 `<YOUR_*>` 占位符，并剔除了含编译配置二进制的 `.apk`、`RID源.7z`、`local.properties` 与编译缓存目录。

---

## 目录导航

- [AI_HANDOFF_CONTEXT.md](AI_HANDOFF_CONTEXT.md) — **完整开发历程（2026-11-25 ~ 2026-12-26）、V1/V2 硬件接线规范、系统架构与 AI 上下文交接总文档**
- [PROJECT-PLAN.md](PROJECT-PLAN.md) — 早期规划与 BOM 参考
- `firmware-4g/` — 双硬件目标 4G+GPS 侦测固件：
  - `env:esp32s3-v2` (**V2.0.0-4G 主力**): `ESP32-S3-N16R8` 核心板 + `M280` 2.8" IPS 竖屏 (`240×320`) + `K1/K2` 实体按键 + 双状态灯 + `MLT-8530` 无源蜂鸣器 + `M800ZG`
  - `env:t-display-s3` (`V1.0.0-4G`): `LILYGO T-Display-S3 (H589)` + `M800ZG`
- `m800zg-test/` — 硬件串口与 4G/GPS 联调测试固件
- `findrid-android/` — Android Jetpack Compose 客户端源码 (`com.findrid.app`)
- `cloud-rid-api/` — 腾讯云 CloudBase 云函数源码
- `gcp-rid-server/` — Google Cloud (GCP) Python3 + SQLite 备用中继服务与部署脚本
- `v2-carrier-design/` — **V2 二代载板最终可下单设计包**（`RID-Detect-V2-CoreBoard_最终可下单版.epro2`、`BOM_JLCPCB_V2_CoreBoard.csv`、`NETLIST_V2_CoreBoard.md`、潮鹰科技矢量/透明 Logo 与整机效果图）
- `v2-3d-shell/` — **V2 掌机 3D 打印外壳 v2.2 生产包**（`RID-Detect-V2-Front.stl/.step`、`RID-Detect-V2-Back.stl/.step`，整套体积 `61.65 cm³` 命中嘉立创免费区间、0 干涉验证 + CadQuery 生成脚本）
- `3d-shell-preview/` — V2 3D 爆炸视图交互预览 (`v2-handheld.html`) 及 V1 外壳设计器 v6 (`index.html`)
- `docs/` — V1 实物对照整机接线线路图、Logo 视觉稿与硬件实物参考图
- `RID源/` — 一代纯本地蓝牙 + 微信小程序参考工程（只读参考）

---

## 编译 / 部署前恢复占位配置清单

在克隆本仓库并重新编译前，请将以下占位符替换为你自己的真实参数：

| 占位符 | 出现位置 | 说明 |
|---|---|---|
| `<YOUR_CLOUDBASE_ENV_DOMAIN>` / `<YOUR_CLOUDBASE_ENV_ID>` | `firmware-4g/src/config.h`、`findrid-android/.../Repository.kt` / `Models.kt` / `ReceiverTab.kt` | 腾讯云 CloudBase HTTP 访问域名与环境 ID |
| `<YOUR_GCP_SERVER_IP>` | `firmware-4g/src/config.h`、`modem_m800.cpp/.h`、`findrid-android/...` | 备用 GCP 中继服务器公网 IP 或域名 |
| `<YOUR_CLOUD_USER>` / `<YOUR_CLOUD_PASSWORD>` | `firmware-4g/src/config.h`、`findrid-android/...` | 预设 4G 设备与 App 登录测试账号密码 |
| `<YOUR_WECHAT_APPID>` | `RID源/rid-detector/miniprogram/project.config.json` 及旧版文档 | 仅旧版微信小程序工程使用 |
| `findrid-android/local.properties` | 参考 `findrid-android/local.properties.example` 创建 | 指定本机 Android SDK 路径 |
