================================================================
RID 侦测器 H589 (LILYGO T-Display S3) 固件发布包
================================================================
更新日期: 2026-08-23

【固件版本】
- 屏幕 UI 版 v0.9.4(2) (170x320 横屏, Type-C 在右; 信号测试版 -100dBm)
- V0.9.4(2) 小修 (2026-08-23):
    · 乱码 SN 污染修复 — applyDecoded 合并前对 BasicID 形态校验(可见字符≥8 含数字≥2),
      非法不覆盖已有合法 SN; 屏幕不再出现 aN|b<> 类乱码 SN (GB46750 product_id 同步校验)
- V0.9.4(1) 小修 (2026-08-23):
    · 补全高度越界过滤 — 大疆 -1000.0 无效高度哨兵值归零, 屏幕高度不再显示 -1000.0m
- V0.9.4 (2026-08-23, 新功能升版本号):
    · 蜂鸣器提示音 (buzzer, GPIO19 外接无源蜂鸣器):
        新目标 → "叮咚"两声; 超高(>120m) → 告警音(急促三连)
        用途: 随身场景锁屏/小程序后台也能听到提示(微信挂起后台小程序, 声音只能设备发)
        config.h: BUZZER_ENABLE=1 / BUZZER_PIN=19
    · 修复 -100 经纬度虚警: sanitizeTarget 越界归零, 屏幕无效坐标显示 "--"
- V0.9.3(8) 小修 (2026-08-22):
    · 虚警过滤加严 — 高度[-1,5000]m / 速度[0,30]m/s(用户规则), 负速度也拦截
- V0.9.3(7) 小修 (2026-08-22):
    · BOOT 硬件中断采样(连按 N 次=翻 N 页, 重绘不吞键)
- V0.9.3(1) 小修 (2026-08-22):
    · 架次划分修复 — lastSeenMs=0(未校时创建/重启后)的记录不再误合并进同一架次,
      同机间隔 >10 分钟必须开新架次(用户规则: 超10分钟再出现算新架次)
- V0.9.3 (2026-08-22):
    · hist 下发过滤修复 — lastSeen=0(未校时)记录也必须下发, 否则新测试记录同步不到小程序
- V0.9.2 (2026-08-22):
    · {"cmd":"sn"} 读 SN 命令 — 小程序"我的"页显示真实 SN(不再显示广播名 RID-Probe)
    · {"cmd":"histclear"} 清空历史命令 — 记录页"清空"联动清除固件 LittleFS 残留
    · hist 下发 24h 过滤 — 只下发最近 24h 记录, 根治"没测到却出现"的幽灵记录
- V0.9.1 (2026-08-22):
    · 背光省电 (PWM 接管 GPIO38, 10min 无数据降亮 40%, 屏幕画"省电"标签)
    · drawTarget 加脏检查 (rssi/alt/lastSeen 变化才 fillScreen, 防侦测到飞机严重闪屏)
    · 翻页立即重绘 (右滑/左滑下一帧立即出图, 不再"看着卡")
    · 信息页 BOOT 键从最后一页直接回首页 (兜底翻页)
- V0.9.0 (2026-08-21):
    · 屏幕显示(机型/ID/RSSI/经纬度/高度/速度/二维码/翻页/触控)
    · GB46750 国标解码 + F3411 双格式并存
    · BLE UART + WiFi 混杂抓包
    · 右上角电量显示(充电中/USB)/低电量红色
    · Button2(GPIO14) 三态: 短按回主页/双击停止恢复侦测/长按睡眠
    · BOOT(GPIO0) 翻页
    · USB 串口校时(批量刷机自动校时)
    · BLE 校时能力保留(UI 不再显示时间)
    · 设备信息页(左右滑最后一页: SN/型号/固件版本/开发者)
    · SN 序列号系统(NVS 持久化, setsn 命令写入, Luhn mod-34 校验)
    · 虚警过滤 / 超限(>120m)目标红色置顶提示

【文件清单】
- merged.bin        (1629808 B) 合并固件 = bootloader+分区+引导+应用
                                批量刷机只需这一个文件
- bootloader.bin    引导程序 (0x0)
- partitions.bin    分区表 (0x8000)
- boot_app0.bin     应用引导 (0xe000)
- firmware.bin      应用固件 (0x10000)
- flash-batch.bat   批量刷机脚本(刷完自动校时)
- sync-time.py      串口校时脚本(批量流水线用)

================================================================
【刷机方法】
================================================================

方法一: 批量刷机(推荐, 产线/多台)
  1. 双击 flash-batch.bat
  2. 插入第一台板子, 回车 -> 自动检测 COM 口并刷入
  3. 显示 [OK] 后拔出, 插入下一台, 回车继续
  4. 全部刷完输入 Q 回车退出

方法二: 单台刷机(指定端口)
  flash-batch.bat COM7

方法三: 手动 esptool 命令
  C:\Users\lee\.platformio\penv\Scripts\python.exe ^
    C:\Users\lee\.platformio\packages\tool-esptoolpy\esptool.py ^
    --chip esp32s3 --port COM7 --baud 921600 ^
    --before default_reset --after hard_reset write_flash -z ^
    --flash_mode dio --flash_freq 80m --flash_size detect ^
    0x0 merged.bin

注意:
  - 刷机前无需进入下载模式, esptool 自动控制 (default_reset)
  - 波特率 921600, 单台约 15-30 秒
  - 若刷机失败: 按住 BOOT 键不放 -> 插 USB -> 松开 BOOT 再刷

================================================================
【如何生成新版固件】(编译出新 firmware.bin 后)
================================================================
1. 在 Cursor 里编译:
   C:\Users\lee\.platformio\penv\Scripts\pio.exe run -e t-display-s3
2. 复制新文件到本目录覆盖:
   firmware\.pio\build\t-display-s3\ 下的
   bootloader.bin / partitions.bin / firmware.bin
3. 重新合并(生成新 merged.bin):
   C:\Users\lee\.platformio\penv\Scripts\python.exe ^
     C:\Users\lee\.platformio\packages\tool-esptoolpy\esptool.py ^
     --chip esp32s3 merge_bin -o merged.bin ^
     0x0 bootloader.bin 0x8000 partitions.bin ^
     0xe000 boot_app0.bin 0x10000 firmware.bin
4. 更新本文件头部版本说明

================================================================
【刷机布局】(ESP32-S3, 16MB flash)
================================================================
0x0      bootloader.bin
0x8000   partitions.bin
0xe000   boot_app0.bin
0x10000  firmware.bin (应用)
