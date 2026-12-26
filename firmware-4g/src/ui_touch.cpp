// CST816 触控实现 (仅 V1 H589 启用; V2-CoreBoard 使用实体按键 K1/K2, 零触控依赖)
#include "ui_touch.h"
#include "config.h"
#include <Arduino.h>

#if UI_HAS_TOUCH
#include <Wire.h>
#include <CST816_TouchLib.h>

using namespace MDO;

class UiTouchObserver : public TouchScreenObserver {
public:
  volatile int gesture = 0;
  volatile int x = -1, y = -1;
  void gestureNotification(int iGestureId, int x, int y, bool bCurrentlyPressed) override {
    gesture = iGestureId;
    this->x = x;
    this->y = y;
  }
  void touchNotification(int x, int y, bool bCurrentlyPressed) override {
    this->x = x;
    this->y = y;
  }
};

static UiTouchObserver s_obs;
static CST816Touch_SWMode s_touch;
static bool s_ok = false;

void uiTouchInit() {
  Wire.begin(18, 17);          // T-Display S3: SDA=18 SCL=17
  Wire.setClock(400000);
  s_ok = s_touch.begin(Wire, &s_obs);
  if (s_ok) {
    s_touch.enableGestureFactory(320, 170);  // 当前实际屏幕 320x170 (横屏)
    s_touch.enableDoubleClickFactory_Elegant();
    Serial.println("[ui] 触控初始化 OK (CST816, 320x170)");
  } else {
    Serial.println("[ui] 触控初始化失败, 仅 BOOT 键翻页可用");
  }
}

int uiTouchPoll() {
  if (!s_ok) return UI_NONE;
  s_touch.control();
  int g = s_obs.gesture;
  s_obs.gesture = 0;   // 消费掉, 下次再取
  switch (g) {
    case TouchScreenController::GESTURE_LEFT:   return UI_SWIPE_LEFT;
    case TouchScreenController::GESTURE_RIGHT:  return UI_SWIPE_RIGHT;
    case TouchScreenController::GESTURE_UP:     return UI_SWIPE_UP;
    case TouchScreenController::GESTURE_DOWN:   return UI_SWIPE_DOWN;
    case TouchScreenController::GESTURE_TOUCH_BUTTON: return UI_TAP;
    case TouchScreenController::GESTURE_DOUBLE_CLICK: return UI_DOUBLE_TAP;
    case TouchScreenController::GESTURE_LONG_PRESS:   return UI_LONG_PRESS;
    default: return UI_NONE;
  }
}
#else
void uiTouchInit() {}
int  uiTouchPoll() { return UI_NONE; }
#endif
