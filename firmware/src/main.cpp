// StockSense node firmware. Codexus Technologies, CT Electronics division.
//
// Core 1 samples the scales and makes local decisions. Core 0 runs Wi-Fi, TLS
// and MQTT. The only path between them is the flash queue, so weighing never
// waits for the network and the network never loses a record.
#include <Arduino.h>
#include <esp_task_wdt.h>
#include <sys/time.h>

#include "app.h"
#include "board.h"
#include "flash_store.h"
#include "net.h"
#include "sensors.h"
#include "settings.h"
#include "ui.h"

using namespace stocksense;

namespace app {
NodeLogic node;
SemaphoreHandle_t node_lock;
volatile Link link = Link::Offline;
volatile uint32_t identify_until = 0;
static uint32_t boot_epoch = 0;

uint32_t epoch(bool& estimated) {
  const time_t t = time(nullptr);
  estimated = t < 1767225600;                     // SNTP has not answered yet
  return estimated ? boot_epoch + millis() / 1000 : (uint32_t)t;
}

void applySettings() {
  Lock l;
  for (int i = 0; i < kChannels; i++) { node.channel(i).configure(settings.ch[i]); node.enable(i, settings.ch_on[i]); }
  node.setConfig(settings.node);
  node.setBadges(settings.badges, settings.nbadges);
}
}  // namespace app

static void storeRecord(void*, Record& r) {
  if (!store::push(r)) log_e("queue write failed");
}

[[maybe_unused]] static void sense(void*) {
  esp_task_wdt_add(nullptr);
  uint32_t t_slow = 0, t_clim = 0, t_clock = 0, t_miss = 0, active_until = 0;
  for (;;) {
    esp_task_wdt_reset();
    const uint32_t ms = millis();
    bool est;
    const uint32_t now = app::epoch(est);

    int32_t raw[3]; bool ready[3] = {false}; bool on[3];
    { app::Lock l; for (int i = 0; i < 3; i++) on[i] = app::node.enabled(i); }
    if (sensors::readWeights(raw, ready, on)) {
      app::Lock l;
      app::node.setClock(now, est);
      bool moving = false;
      for (int i = 0; i < 3; i++) {
        if (ready[i]) app::node.onSample(i, raw[i], ms);
        moving |= on[i] && app::node.channel(i).moving();
      }
      if (moving) active_until = ms + 3000;
    }
    if (ms - t_miss >= (sensors::rate80() ? 13u : 100u)) {
      t_miss = ms;
      static uint32_t seen[3];
      app::Lock l;
      for (int i = 0; i < 3; i++) {
        if (ready[i]) seen[i] = ms;
        else if (on[i] && ms - seen[i] > 300) app::node.onMissed(i);
      }
    }
    // On mains the converters stay at 80 SPS for the fastest alarm. On battery
    // they idle at 10 SPS and speed up while something is moving.
    const bool fast = app::node.mains() || (int32_t)(active_until - ms) > 0;
    if (fast != sensors::rate80()) {
      sensors::setRate80(fast);
      app::Lock l;
      for (int i = 0; i < 3; i++) app::node.channel(i).setSampleRate(fast ? 80 : 10);
    }

    if (ms - t_slow >= 50) {
      t_slow = ms;
      Uid uid;
      const bool card = sensors::readBadge(uid);
      const float mv = sensors::mainsVolts(), bv = sensors::batteryVolts();
      {
        app::Lock l;
        app::node.setClock(now, est);
        if (card) app::node.onBadge(uid, ms);
        app::node.onPower(mv, bv, ms);
        app::node.tick(ms);
      }
      switch (ui::button(ms)) {
        case ui::Press::Short: {
          app::Lock l;
          // Tare only empty platforms: channels that hold an item keep their zero
          for (int i = 0; i < 3; i++)
            if (on[i] && app::node.channel(i).config().unit_weight_g <= 0 && app::node.channel(i).tare()) settings.ch[i] = app::node.channel(i).config();
          settings.saveChannels();
          app::node.silence();
          break;
        }
        case ui::Press::Long: net::startSetupPortal(); break;
        default: break;
      }
      ui::update(ms);
    }
    if (!t_clim || ms - t_clim >= 10000) {
      t_clim = ms | 1;
      float t, h;
      const bool ok = sensors::readClimate(t, h);
      app::Lock l;
      if (ok) app::node.onClimate(t, h); else app::node.onClimateFault();
    }
    if (!est && ms - t_clock >= 600000) { t_clock = ms; Settings::storeEpoch(now); }
    vTaskDelay(pdMS_TO_TICKS(2));
  }
}

#ifdef STOCKSENSE_SELFTEST
// Synthetic run for QEMU and CI: real queue, real flash, invented sensor values.
static void selftest() {
  ChannelConfig k; k.tare_counts = 84210; k.unit_weight_g = 65; k.min_qty = 5;
  uint32_t ms = 1000;
  app::node.channel(0).configure(k); app::node.enable(0, true);
  app::node.setClock(1793025000, false);
  app::node.onPower(5.0f, 4.1f, ms); app::node.onClimate(28.4f, 61);
  const uint32_t before = store::pending();
  auto load = [&](float g, int n) { while (n--) { ms += 100; app::node.onSample(0, 84210 + (int32_t)((g + (n % 3 - 1) * 0.1f) * 859), ms); } };
  load(1950, 40); app::node.emitTelemetry(); load(650, 40); app::node.emitTelemetry();
  static char json[1024]; Record r; uint32_t slot; int shown = 0;
  for (uint32_t i = before; store::peek(i, r, slot); i++) {
    if (recordToJson(r, settings.device_id.c_str(), FW_VERSION, nullptr, store::pending(), 0, json, sizeof json)) { Serial.println(json); shown++; }
  }
  const uint32_t t0 = micros(); for (int i = 0; i < 200; i++) { memset(&r, 0, sizeof r); r.kind = 1; store::push(r); }
  Serial.printf("SELFTEST qty=%ld records=%d queue_capacity=%lu push_us=%lu heap=%lu %s\n", (long)app::node.channel(0).quantity(), shown,
                (unsigned long)store::capacity(), (unsigned long)((micros() - t0) / 200), (unsigned long)ESP.getFreeHeap(),
                app::node.channel(0).quantity() == 10 && shown >= 3 ? "PASS" : "FAIL");
}
#endif

void setup() {
  Serial.begin(115200);
  Serial.printf("\nStockSense node, firmware %s\n", FW_VERSION);
  app::node_lock = xSemaphoreCreateRecursiveMutex();
  settings.load();
  app::boot_epoch = Settings::lastEpoch();
  const uint32_t t0 = millis();
  if (!store::begin()) Serial.println("offline queue unavailable: check the partition table");
  Serial.printf("id %s, %lu records waiting, queue scan %lu ms\n", settings.device_id.c_str(), (unsigned long)store::pending(), (unsigned long)(millis() - t0));
  app::node.begin(storeRecord, nullptr);
  app::applySettings();
#ifdef STOCKSENSE_SELFTEST
  selftest();
#else
  const esp_task_wdt_config_t wd = {.timeout_ms = 20000, .idle_core_mask = 0, .trigger_panic = true};
  esp_task_wdt_reconfigure(&wd);
  sensors::begin();
  ui::begin();
  bool est; const uint32_t now = app::epoch(est);
  app::node.setClock(now, est);
  app::node.onPower(sensors::mainsVolts(), sensors::batteryVolts(), millis());
  app::node.emitBoot();
  xTaskCreatePinnedToCore(sense, "sense", 8192, nullptr, 5, nullptr, 1);
  net::begin();
#endif
}

void loop() { vTaskDelay(portMAX_DELAY); }
