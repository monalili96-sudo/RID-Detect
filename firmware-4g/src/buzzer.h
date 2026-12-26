#pragma once
// 蜂鸣器提示音 (buzzer)
// - 发现新目标: 叮咚两声
// - 超高目标(>120m): 告警音(急促三连)
// 硬件: 外接无源蜂鸣器到 BUZZER_PIN(GPIO19) + GND(有源蜂鸣器也可, 响度略差)
// 时序: 非阻塞状态机, 主循环调 buzzerUpdate() 驱动
// 若未接蜂鸣器: BUZZER_ENABLE=0 关闭, GPIO 悬空无副作用

void buzzerInit();      // 初始化 GPIO(enable=0 时 no-op)
void buzzerDingDong();  // 叮咚两声(发现新目标)
void buzzerAlarm();     // 告警音(超高目标, 急促)
void buzzerClick();     // 短促按键/确认滴声
void buzzerSetMuted(bool muted);  // 静音开关(静音时立即停声并屏蔽告警)
bool buzzerIsMuted();             // 查询静音状态
void buzzerUpdate();    // 主循环调用: 推进音调时序(需在 uiLoop 中调用)
bool buzzerBusy();      // 是否正在播放(供触发防抖参考)
