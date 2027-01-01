// One weighing channel: raw 24-bit counts in, calibrated weight, quantity and
// stock-movement events out. Owns calibration, filtering and event detection.
#pragma once
#include <stdint.h>

#include "filter.h"

namespace stocksense {

enum class Event : uint8_t {
  None = 0,
  StockAdded = 1,
  StockRemoved = 2,
  UnauthRemoval = 3,
  BulkRemoval = 4,
  StockLow = 5,
  StockOut = 6,
  PowerOutage = 7,
  PowerRestored = 8,
  OverTemperature = 9,
  HighHumidity = 10,
  SensorFault = 11,
  Overload = 12,
  BadgeScan = 13,
  Boot = 14,
  EnvNormal = 15,
  SensorRecovered = 16,
  LowBattery = 17,
  OffHoursRemoval = 18,
};
const char* eventName(Event e);
const char* eventSeverity(Event e);

struct ChannelConfig {
  float counts_per_g = 859.0f;  // 5 kg, 2 mV/V cell at gain 128
  int32_t tare_counts = 0;
  float unit_weight_g = 0;      // 0 = not assigned to an item yet
  float capacity_g = 5000;
  int32_t min_qty = 0;          // reorder point that raises STOCK_LOW
  int32_t bulk_qty = 0;         // removals of this size or more are "bulk"; 0 = off
  float temp_coeff_g_per_c = 0; // zero drift compensation around 25 C
};

struct Movement {
  Event type = Event::None;
  float before_g = 0, after_g = 0;
  int32_t qty_delta = 0, qty_after = 0;
};

class BinChannel {
 public:
  static constexpr int32_t kAdcMax = 8388607, kAdcMin = -8388608;

  void configure(const ChannelConfig& c);
  const ChannelConfig& config() const { return cfg_; }
  void setSampleRate(uint8_t hz);

  // Feed one ADC conversion. Returns true when `out` holds a finished movement.
  bool sample(int32_t raw, float temp_c, Movement& out);
  // Call when the ADC did not deliver a conversion in time.
  void missed();

  // Zero the platform at the present load. Needs a stable reading.
  bool tare();
  // Second calibration point: a known mass is on the platform after tare().
  bool calibrate(float reference_g);

  float weight() const { return weight_; }          // net grams, filtered
  int32_t quantity() const;                          // whole units from the settled weight
  int32_t raw() const { return raw_; }
  bool stable() const { return stable_; }
  bool faulty() const { return faulty_; }
  bool overloaded() const { return overload_; }
  bool moving() const { return moving_; }
  // True as soon as weight leaves the platform, before the reading has settled.
  // Drives the local buzzer, which has to react faster than the event record.
  bool fastDrop() const { return fast_drop_; }
  float stepThreshold() const;

 private:
  int32_t toQty(float g) const;
  ChannelConfig cfg_;
  Median5 median_;
  AdaptiveEma ema_;
  StabilityWindow window_;
  float weight_ = 0, baseline_ = 0, anchor_ = 0, raw_mean_ = 0;
  int32_t raw_ = 0;
  uint8_t miss_ = 0, sat_ = 0, drop_n_ = 0, hz_ = 10;
  bool primed_ = false, stable_ = false, faulty_ = false, overload_ = false;
  bool moving_ = false, fast_drop_ = false;
};

}  // namespace stocksense
