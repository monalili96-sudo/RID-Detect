# RID Detect 整机硬件接线线路图

![RID Detect 硬件接线线路图](C:/Users/lee/.gemini/antigravity/brain/7452780a-7788-40cc-93e7-3775b90ea61b/rid_detect_wiring_diagram.png)

> [!IMPORTANT]
> 1. **`M800ZG VIN` 严禁接 `H589 5V`**，必须接自锁开关之后的电池正极总线 **`VCC_SW`（3.3–4.2V 粗线）**。
> 2. **电池无插头裸线防短路**：先用绝缘胶带包住电池红黑线头，等串口、蜂鸣器与开关细线全部焊完并测通断无短路后，**最后再把电池黑线直焊到 H589 `BAT- / GND` 焊盘、红线焊到开关触点 A**。
> 3. **一孔一线免并线**：电池黑线、`M800ZG GND`、蜂鸣器 `GND` 分别单独焊在 H589 不同 `GND` / `BAT-` 焊盘上；先接好 4G 天线、25×25 GPS 天线并插稳 SIM 卡再按下开关上电。
