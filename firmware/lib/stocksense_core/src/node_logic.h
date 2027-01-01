// Node-level decisions shared by every target: who took the stock, power and
// climate alarms, and turning sensor state into queue records.
#pragma once
#include <stdint.h>

#include "bin_channel.h"
#include "flash_queue.h"

namespace stocksense {

constexpr uint8_t kChannels = 3;
constexpr uint8_t kMaxBadges = 32;

struct NodeConfig {
  uint32_t telemetry_interval_s = 30;
  uint32_t auth_window_s = 30;     // a badge scan authorises removals this long
  float temp_max_c = 35, hum_max_pct = 75;
  int8_t open_hour = -1, close_hour = -1;  // -1 = always open
  int16_t tz_offset_min = 330;     // Sri Lanka, UTC+05:30
  bool require_badge = true;
};

struct Uid {
  uint8_t b[7] = {0};
  uint8_t len = 0;
  bool operator==(const Uid& o) const;
};

// Callback used for every record the node wants stored and sent.
typedef void (*RecordSink)(void* ctx, Record& r);

class NodeLogic {
 public:
  void begin(RecordSink sink, void* ctx) { sink_ = sink; ctx_ = ctx; }
  void setConfig(const NodeConfig& c) { cfg_ = c; }
  const NodeConfig& config() const { return cfg_; }
  void setBadges(const Uid* list, uint8_t n);

  BinChannel& channel(uint8_t i) { return ch_[i]; }
  void enable(uint8_t i, bool on) { on_[i] = on; }
  bool enabled(uint8_t i) const { return on_[i]; }

  // now: unix seconds. ms: free-running milliseconds.
  void setClock(uint32_t now, bool estimated) { now_ = now; est_ = estimated; }
  void onSample(uint8_t i, int32_t raw, uint32_t ms);
  void onMissed(uint8_t i);
  void onBadge(const Uid& uid, uint32_t ms);
  void onClimate(float temp_c, float hum_pct);
  void onClimateFault();
  void onPower(float mains_v, float battery_v, uint32_t ms);
  void tick(uint32_t ms);           // periodic telemetry
  void emitBoot();
  void emitTelemetry();

  bool authorised(uint32_t ms) const;
  bool alarm(uint32_t ms) const { return alarm_until_ && (int32_t)(alarm_until_ - ms) > 0; }
  void silence() { alarm_until_ = 0; }
  bool mains() const { return mains_; }
  uint8_t batteryPercent() const { return batt_pct_; }
  float batteryVolts() const { return batt_v_; }
  float temperature() const { return temp_; }
  float humidity() const { return hum_; }

 private:
  void emit(Event e, uint8_t ch, const Movement* m, const Uid* uid);
  void header(Record& r, RecordKind k);
  bool offHours() const;

  RecordSink sink_ = nullptr;
  void* ctx_ = nullptr;
  NodeConfig cfg_;
  BinChannel ch_[kChannels];
  bool on_[kChannels] = {true, false, false};
  bool was_faulty_[kChannels] = {false}, was_over_[kChannels] = {false};
  int8_t low_state_[kChannels] = {0};  // 0 ok, 1 low, 2 out
  Uid badges_[kMaxBadges];
  uint8_t nbadges_ = 0;
  Uid who_;
  uint32_t auth_until_ = 0, alarm_until_ = 0, last_tel_ = 0, mains_lost_ms_ = 0;
  bool auth_ = false, est_ = true, mains_ = true, mains_pending_ = false;
  bool hot_ = false, humid_ = false, climate_fault_ = false, batt_low_ = false, ticked_ = false;
  uint32_t now_ = 0;
  float temp_ = NAN_VALUE(), hum_ = NAN_VALUE(), batt_v_ = 0;
  uint8_t batt_pct_ = 0;
  static constexpr float NAN_VALUE() { return __builtin_nanf(""); }
};

uint8_t liIonPercent(float volts);

// JSON encoders. Return the number of bytes written (0 = buffer too small).
int recordToJson(const Record& r, const char* device_id, const char* fw, const NodeLogic* node,
                 uint32_t queued, int rssi, char* out, int cap);
const char* recordTopicSuffix(const Record& r);
void isoTime(uint32_t unix_s, char out[21]);

}  // namespace stocksense
