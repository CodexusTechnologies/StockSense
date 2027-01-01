#include "bin_channel.h"

#include <math.h>

namespace stocksense {

const char* eventName(Event e) {
  switch (e) {
    case Event::StockAdded: return "STOCK_ADDED";
    case Event::StockRemoved: return "STOCK_REMOVED";
    case Event::UnauthRemoval: return "ANOMALY_UNAUTHENTICATED_REMOVAL";
    case Event::BulkRemoval: return "ANOMALY_BULK_REMOVAL";
    case Event::StockLow: return "STOCK_LOW";
    case Event::StockOut: return "STOCK_OUT";
    case Event::PowerOutage: return "POWER_OUTAGE";
    case Event::PowerRestored: return "POWER_RESTORED";
    case Event::OverTemperature: return "OVER_TEMPERATURE";
    case Event::HighHumidity: return "HIGH_HUMIDITY";
    case Event::SensorFault: return "SENSOR_FAULT";
    case Event::Overload: return "OVERLOAD";
    case Event::BadgeScan: return "BADGE_SCAN";
    case Event::Boot: return "BOOT";
    case Event::EnvNormal: return "ENV_NORMAL";
    case Event::SensorRecovered: return "SENSOR_RECOVERED";
    case Event::LowBattery: return "LOW_BATTERY";
    case Event::OffHoursRemoval: return "ANOMALY_OFF_HOURS_REMOVAL";
    default: return "NONE";
  }
}

const char* eventSeverity(Event e) {
  switch (e) {
    case Event::UnauthRemoval:
    case Event::BulkRemoval:
    case Event::OffHoursRemoval:
    case Event::StockOut:
    case Event::Overload:
    case Event::SensorFault: return "HIGH";
    case Event::StockLow:
    case Event::PowerOutage:
    case Event::OverTemperature:
    case Event::HighHumidity:
    case Event::LowBattery: return "MEDIUM";
    default: return "INFO";
  }
}

void BinChannel::configure(const ChannelConfig& c) {
  const bool scale_changed = c.counts_per_g != cfg_.counts_per_g || c.tare_counts != cfg_.tare_counts;
  cfg_ = c;
  if (cfg_.counts_per_g == 0) cfg_.counts_per_g = 1;  // never divide by zero
  if (scale_changed) { primed_ = false; median_.reset(); ema_.reset(); window_.reset(); }
}

void BinChannel::setSampleRate(uint8_t hz) {
  if (hz == hz_ || hz == 0) return;
  hz_ = hz;
  // 0.5 s settling window at either ADC speed
  window_.resize(hz >= 40 ? 40 : 5);
}

float BinChannel::stepThreshold() const {
  // Half a unit separates "one item moved" from noise. The floor is 0.02 % of
  // capacity (1 g on a 5 kg cell) because nothing below that is trustworthy.
  const float floor_g = cfg_.capacity_g * 0.0002f;
  const float half = cfg_.unit_weight_g * 0.5f;
  return half > floor_g ? half : floor_g;
}

int32_t BinChannel::toQty(float g) const {
  if (cfg_.unit_weight_g <= 0) return 0;
  const long q = lroundf(g / cfg_.unit_weight_g);
  return q < 0 ? 0 : (int32_t)q;
}

int32_t BinChannel::quantity() const { return toQty(baseline_); }

void BinChannel::missed() {
  const uint8_t limit = hz_ >= 40 ? 80 : 10;  // one second without data
  if (miss_ < limit) miss_++;
  if (miss_ >= limit) faulty_ = true;
}

bool BinChannel::sample(int32_t raw, float temp_c, Movement& out) {
  raw_ = raw;
  // A rail-to-rail code means a broken bridge wire, not a real load.
  const bool railed = raw >= kAdcMax - 1 || raw <= kAdcMin + 1;
  if (railed) {
    if (sat_ < 5) sat_++;
    if (sat_ >= 5) faulty_ = true;
    return false;
  }
  if (faulty_) {  // data is back: restart the filters, keep the last known stock
    faulty_ = false;
    median_.reset(); ema_.reset(); window_.reset();
  }
  sat_ = 0; miss_ = 0;

  float g = (float)(raw - cfg_.tare_counts) / cfg_.counts_per_g;
  if (!isnan(temp_c)) g -= cfg_.temp_coeff_g_per_c * (temp_c - 25.0f);

  const float step = stepThreshold();
  const float m = median_.push(g);
  weight_ = ema_.push(m, step);
  window_.push(m);
  raw_mean_ += (primed_ ? 0.2f : 1.0f) * ((float)raw - raw_mean_);
  overload_ = weight_ > cfg_.capacity_g * 1.05f;

  const float stab = step * 0.6f;
  stable_ = window_.full() && window_.range() <= stab;

  if (!primed_) {
    if (stable_) { baseline_ = anchor_ = window_.mean(); primed_ = true; }
    return false;
  }

  // Early warning: two filtered samples in a row well below the settled level.
  if (baseline_ - m > step) { if (drop_n_ < 255) drop_n_++; } else drop_n_ = 0;
  fast_drop_ = drop_n_ >= 2;
  moving_ = fabsf(m - baseline_) > step || !stable_;

  if (!stable_) return false;
  const float settled = window_.mean();
  const float delta = settled - baseline_;
  const float drift = settled - anchor_;
  if (fabsf(delta) <= step && fabsf(drift) <= step) {
    // Follow load-cell creep, but only within half a unit of the anchor so that
    // taking stock out very slowly is still reported.
    baseline_ += 0.02f * delta;
    return false;
  }

  out.before_g = fabsf(delta) > step ? baseline_ : anchor_;
  out.after_g = settled;
  out.qty_after = toQty(settled);
  out.qty_delta = out.qty_after - toQty(out.before_g);
  out.type = settled > out.before_g ? Event::StockAdded : Event::StockRemoved;
  baseline_ = anchor_ = settled;
  drop_n_ = 0; fast_drop_ = false; moving_ = false;
  // Half-unit rounding can leave a step with no whole unit in it: not stock.
  if (cfg_.unit_weight_g > 0 && out.qty_delta == 0) return false;
  return true;
}

bool BinChannel::tare() {
  if (!stable_ || faulty_) return false;
  ChannelConfig c = cfg_;
  c.tare_counts = (int32_t)lroundf((float)c.tare_counts + window_.mean() * c.counts_per_g);
  configure(c);
  return true;
}

bool BinChannel::calibrate(float reference_g) {
  if (!stable_ || faulty_ || reference_g <= 0) return false;
  ChannelConfig c = cfg_;
  const float counts = window_.mean() * c.counts_per_g;  // counts above tare
  // Reject a reference that produced almost no signal (mass not on the platform).
  if (fabsf(counts) < 1000.0f) return false;
  c.counts_per_g = counts / reference_g;
  configure(c);
  return true;
}

}  // namespace stocksense
