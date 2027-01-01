#include "ui.h"

#include <Arduino.h>
#include <SSD1306Wire.h>
#include <Wire.h>

#include "app.h"
#include "board.h"
#include "flash_store.h"
#include "settings.h"

namespace ui {
static SSD1306Wire* oled = nullptr;

void begin() {
  pinMode(pin::BUZZER, OUTPUT); digitalWrite(pin::BUZZER, LOW);
  pinMode(pin::LED_GREEN, OUTPUT); pinMode(pin::LED_RED, OUTPUT);
  pinMode(pin::BUTTON, INPUT_PULLUP);
  Wire.beginTransmission(0x3C);
  if (Wire.endTransmission() != 0) return;   // the display is optional
  oled = new SSD1306Wire(0x3C, pin::I2C_SDA, pin::I2C_SCL);
  oled->init(); oled->flipScreenVertically();
}

Press button(uint32_t ms) {
  static uint32_t down = 0; static bool fired = false;
  const bool pressed = digitalRead(pin::BUTTON) == LOW;
  if (pressed && !down) { down = ms | 1; fired = false; }
  if (pressed && !fired && ms - down >= 5000) { fired = true; return Press::Long; }
  if (!pressed && down) { const uint32_t held = ms - down; down = 0; if (!fired && held >= 50) return Press::Short; }
  return Press::None;
}

void update(uint32_t ms) {
  bool alarm, mains, fault = false; uint8_t batt; float t, h;
  struct { bool on, fault, stable; float g; int32_t q; bool item; } c[3];
  {
    app::Lock l;
    alarm = app::node.alarm(ms); mains = app::node.mains(); batt = app::node.batteryPercent();
    t = app::node.temperature(); h = app::node.humidity();
    for (int i = 0; i < 3; i++) {
      auto& k = app::node.channel(i);
      c[i] = {app::node.enabled(i), k.faulty(), k.stable(), k.weight(), k.quantity(), k.config().unit_weight_g > 0};
      fault |= c[i].on && c[i].fault;
    }
  }
  const bool find = (int32_t)(app::identify_until - ms) > 0;
  digitalWrite(pin::BUZZER, alarm ? (ms / 120) % 2 : find && (ms / 500) % 4 == 0);
  const app::Link link = app::link;
  // Green: solid = cloud, slow blink = Wi-Fi only, fast blink = setup, off = offline
  digitalWrite(pin::LED_GREEN, link == app::Link::Online || (link == app::Link::Wifi && (ms / 500) % 2) || (link == app::Link::Setup && (ms / 120) % 2));
  digitalWrite(pin::LED_RED, alarm || fault || find || (!mains && (ms / 1000) % 2));

  static uint32_t last = 0;
  if (!oled || ms - last < 500) return;
  last = ms;
  oled->clear();
  oled->setFont(ArialMT_Plain_10);
  oled->setTextAlignment(TEXT_ALIGN_LEFT);
  static const char* L[] = {"SETUP", "OFFLINE", "WI-FI", "ONLINE"};
  oled->drawString(0, 0, L[(int)link]);
  oled->setTextAlignment(TEXT_ALIGN_RIGHT);
  oled->drawString(128, 0, mains ? "Mains" : "Battery " + String(batt) + "%");
  for (int i = 0; i < 3; i++) {
    if (!c[i].on) continue;
    const int y = 12 + i * 13;
    oled->setTextAlignment(TEXT_ALIGN_LEFT);
    oled->drawString(0, y, "Bin " + String(i + 1));
    oled->setTextAlignment(TEXT_ALIGN_RIGHT);
    oled->drawString(128, y, c[i].fault ? String("Check sensor") : (c[i].item ? String(c[i].q) + " pcs  " : String("")) + String(c[i].g, 0) + " g");
  }
  oled->setTextAlignment(TEXT_ALIGN_LEFT);
  if (link == app::Link::Setup) oled->drawString(0, 52, "Join Wi-Fi StockSense-" + settings.device_id.substring(settings.device_id.length() - 4));
  else {
    if (!isnan(t)) oled->drawString(0, 52, String(t, 1) + " C  " + String(h, 0) + " %");
    oled->setTextAlignment(TEXT_ALIGN_RIGHT);
    oled->drawString(128, 52, "Queue " + String(store::pending()));
  }
  oled->display();
}
}  // namespace ui
