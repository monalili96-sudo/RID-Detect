#pragma once
// 屏幕 UI: T-Display S3 (ST7789 240x135) 主界面
// 布局: 顶部状态栏 / 机型+状态+页码 / ID / RSSI+信号柱 / 经度 / 纬度 / 高度速度 / 底部状态栏 / 二维码
// 交互: 左右滑动翻页, 点击二维码放大(全屏), BOOT 键翻页兜底

void uiInit();          // 初始化屏幕+触控(在 setup 中调用一次)
void uiLoop();          // 轮询触控/按键并刷新屏幕(在 loop 中调用)
