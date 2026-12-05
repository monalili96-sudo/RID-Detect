#pragma once
// 触控模块: CST816 (T-Display S3) 手势输入, 隔离在独立文件便于调试

// 触摸事件
enum {
  UI_NONE = 0,
  UI_SWIPE_LEFT,    // 左滑 → 下一页
  UI_SWIPE_RIGHT,   // 右滑 → 上一页
  UI_SWIPE_UP,
  UI_SWIPE_DOWN,
  UI_TAP,           // 单击
  UI_DOUBLE_TAP,
  UI_LONG_PRESS
};

void uiTouchInit();   // 初始化触控 (setup 调用)
int  uiTouchPoll();   // 返回最近一次手势 (loop 轮询), 每次只返回一次
