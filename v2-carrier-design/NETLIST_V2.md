# RID Detect V2 载板（74 × 82 mm）完整电气网表与嘉立创导入核对清单

> **配套文件**：[V2-HARDWARE-SPEC.md](../v2-carrier-design/V2-HARDWARE-SPEC.md)、[BOM_JLCPCB_V2.csv](../v2-carrier-design/BOM_JLCPCB_V2.csv)、[v2_layout_preview.png](../v2-carrier-design/v2_layout_preview.png)
> **重要安全说明**：在嘉立创 EDA 专业版 / KiCad 建立原理图符号时，**`ETA6003Q3Q`（`C5455585`）的 Pin 编号、NTC 分压、ENB/ENPPB 与 RSET 阻值公式务必直接调用立创官方 EDA 封装库符号并对照原厂 Datasheet 复核**，不要盲信第三方摘要。

---

## 1. 核心供电与充电网络

| 网络名 | 起点引脚 | 终点引脚 / 器件 | 走线与布局要求 |
| :--- | :--- | :--- | :--- |
| `VBUS_5V` | `J_USB` (`VBUS` 全部引脚) | `U4` (`VBUS`) + `U2 ETA6003` (`IN` + `10uF`) | 线宽 ≥ `1.0 mm` |
| `CC1` / `CC2` | `J_USB` (`CC1` / `CC2`) | 各自经 `5.1kΩ` (`R_CC1`/`R_CC2`) 接 `GND` | 必须保留，兼容 C-to-C 快充线 |
| `USB_D-` | `J_USB` (`D-` 两组并联) | `U4 USBLC6` → `U1` Pad 13 (`IO19`) | `90Ω` 差分等长，远离 4G/DC-DC 电感 |
| `USB_D+` | `J_USB` (`D+` 两组并联) | `U4 USBLC6` → `U1` Pad 14 (`IO20`) | 同上 |
| `VBAT` | `J_BAT1` (`KF250-2P` Pin1 `BAT+`)<br>∥ `J_BAT2` (`PH2.0-2P` Pin1) | `U2 ETA6003` (`BATT`) + `10uF` 对地 | 线宽 ≥ `1.5 mm` / 铺铜；**板面务必大字丝印 `BAT+ / BAT-` 防反接！** |
| `VSYS` | `U2 ETA6003` (`SYS`) + 滤波电容 | `SW_PWR`（电源总开关输入端） | 关机时仅断开 `VSYS → VCC_SW`，电池端仍可 `1.5–2A` 充电 |
| `VCC_SW` | `SW_PWR`（开关输出端） | • `J_M800` Pin 1 (`VIN`) + **`C_BULK 470uF` 钽电容**<br>• `U3 SY8089AAAC` Pin 4 (`IN`) & Pin 1 (`EN`)<br>• `R_ADC1 100kΩ` 上端<br>• `BZ1` 正极（与 `D1` 续流并接） | 主功率干路，铺铜或线宽 ≥ `1.5 mm` |
| `VCC_3V3` | `U3 SY8089AAAC` Pin 3 (`LX`) → `L1 2.2uH` → `22uF` | • `U1` Pad 2 (`3V3`) + `22uF+100nF`<br>• `J_LCD` Pin 2 (`VCC`)（预留 `0Ω` 跳选 `VCC_3V3` / `VCC_SW`）<br>• `R_EN / R_K1~3` 上拉端 | `SY8089` Pin 5 (`FB`) 接 `R_FB1 (453kΩ)` 至 `VCC_3V3`、`R_FB2 (100kΩ)` 至 `GND`（实出 `3.318V`） |
| `GND` | 全板统一铺地 | `U1` Pad 1/40/41(EPAD)、`J_USB`、`J_BAT1/2` Pin2、`J_M800` Pin2、`J_LCD` Pin1、`U2/U3/U4` | 双层板尽量底面完整铺地；`WROOM-1U` 下方无需净空，**唯独 GPS 陶瓷天线正下方做全层无铜净空区！** |

---

## 2. `ESP32-S3-WROOM-1U` (`U1`, `C3013946`) 完整外设连线表

| U1 Pad | GPIO | 网络名 | 连接目标 |
| :---: | :---: | :--- | :--- |
| 3 | `EN` | `CHIP_EN` | `R_EN 10kΩ` → `VCC_3V3`；`C_EN 1uF` → `GND`；`SW_RST` → `GND` |
| 4 | `IO4` | `KEY_PAGE` | `SW1`（按下接地）+ `10kΩ` 上拉 + `100nF` 防抖 |
| 5 | `IO5` | `KEY_MUTE` | `SW2`（按下接地）+ `10kΩ` 上拉 + `100nF` 防抖 |
| 6 | `IO6` | `KEY_SYNC` | `SW3`（按下接地）+ `10kΩ` 上拉 + `100nF` 防抖 |
| 7 | `IO7` | `BUZZER_EN` | `R_GATE 1kΩ` → `Q1 (2N7002)` Gate；Drain → `BZ1 (-)`；Source → `GND`；`BZ1 (+)` → `VCC_SW`（并联 `SS34` 或普通续流二极管，阴极朝 `VCC_SW`） |
| 8 | `IO15` | `LED_STAT` | `R_LED 1kΩ` → `LED_STAT (+)` → `GND` |
| 9 | `IO16` | `M800_RST` | `R_MRST 1kΩ` → `J_M800` Pin 6 (`RST`) |
| 10 | `IO17` | `M800_TX` | `J_M800` Pin 3 (`RXD`)（交叉：ESP32 发 → 模组收） |
| 11 | `IO18` | `M800_RX` | `J_M800` Pin 4 (`TXD`)（交叉：模组发 → ESP32 收） |
| 12 | `IO8` | `EXT_IO8` | 测试焊盘（备扩） |
| 13 | `IO19` | `USB_D-` | `U4` → `J_USB` `D-` |
| 14 | `IO20` | `USB_D+` | `U4` → `J_USB` `D+` |
| 17 | `IO9` | `LCD_DC` | `J_LCD` Pin 6 (`DC`) |
| 18 | `IO10` | `LCD_CS` | `J_LCD` Pin 7 (`CS`) |
| 19 | `IO11` | `LCD_MOSI` | `J_LCD` Pin 4 (`SDA`) |
| 20 | `IO12` | `LCD_SCK` | `J_LCD` Pin 3 (`SCL`) |
| 21 | `IO13` | `LCD_BLK` | `J_LCD` Pin 8 (`BLK`)（5kHz PWM 调光） |
| 22 | `IO14` | `LCD_RST` | `J_LCD` Pin 5 (`RES`) |
| 26 | `IO0` | `BOOT_BTN` | `SW_BOOT`（按下接地，仅首烧/救砖用） |
| 36 | `IO44` | `U0RXD_TP` | 测试焊盘 |
| 37 | `IO43` | `U0TXD_TP` | 测试焊盘 |
| 39 | `IO1` | `BAT_ADC` | `R_ADC1 (100kΩ)` 接 `VCC_SW`、`R_ADC2 (100kΩ)` 接 `GND`、并 `100nF` 对地 |

*(严禁连接：`IO35/36/37` 内部 PSRAM；`IO3/45/46` Strapping 引脚。)*

---

## 3. 两个接插件镜像防反核对（极易画反，务必二次确认！）

1. **`J_LCD`（`M280` 2.8 寸屏，焊在载板背面、正面屏针穿过 PCB 直插）**：
   * 正面视角（看屏幕玻璃面），`J1` 居中距顶边 `2.00 mm`，**从左到右**：
     `Pin 1: GND (方焊盘)` | `Pin 2: VCC` | `Pin 3: SCL` | `Pin 4: SDA` | `Pin 5: RES` | `Pin 6: DC` | `Pin 7: CS` | `Pin 8: BLK`
   * **载板背面丝印视角**下，顺序为从右到左：`Pin 1 (GND 方焊盘)` 在**右侧**！画板时务必打开 3D 预览将屏幕模拟翻转插入确认！
2. **`J_M800`（`M800ZG`，插在载板背面，金属屏蔽壳朝向后盖）**：
   * 模组正面（看移远屏蔽壳面）顶排从左到右：
     `Pin 1: VIN` | `Pin 2: GND` | `Pin 3: RXD` | `Pin 4: TXD` | `Pin 5: DTR (悬空)` | `Pin 6: RST` | `Pin 7: RI (悬空)` | `Pin 8: 1PPS (悬空)`
   * **旁切避空槽**：在 `M800ZG` 下排右侧 `1×4P` 调试排针对应位置切 **`13 × 5 mm` 矩形非金属化槽（NPTH Cutout）**，消除任何批次针距公差，且 SIM 卡槽开口朝向载板外缘方便插拔。

---

## 4. 嘉立创打样与 SMT 投产前必过 4 步检查

1. **1:1 纸面套位检验**：导出 PCB 1:1 PDF 打印在 A4 纸上，把手头 **`M800ZG`** 与 **`M280` 屏**、**`5000mAh` 电池** 直接放到纸上逐孔比对，确认排母位置、4P 避空槽、SIM 卡插拔方向零干涉；
2. **DRC 全绿**：检查 `VCC_SW` 线宽 ≥ `1.5 mm`、`VCC_3V3` ≥ `0.8 mm`、USB 差分对称、最小线距与孔径符合嘉立创工艺；
3. **贴片极性 3D 复检**：嘉立创下单页面打开 **SMT 贴片 3D 预览**，肉眼确认 `U1 (WROOM-1U)` 原生 `IPEX` 方向、`U2 (ETA6003)` 1 脚圆点、`C_BULK` 钽电容极性横杠、`J_USB` 伸出板边方向、`J_BAT1/2` 开口朝下；
4. **首板 5 片分阶段调试**：首片到货先**不插 `M800ZG` 和电池**，先插 Type-C 测 `VCC_3V3 = 3.30V` 且电脑能识别 `ESP32-S3 USB` 刷入固件，再接入 `M800ZG`、`M280` 与电池。
