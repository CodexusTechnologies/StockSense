#include "node_logic.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

namespace stocksense {

bool Uid::operator==(const Uid& o) const { return len && len == o.len && !memcmp(b, o.b, len); }

uint8_t liIonPercent(float v) {
  // Resting curve of a typical 18650 cell at light load
  static const float V[] = {3.00f, 3.45f, 3.60f, 3.68f, 3.74f, 3.77f, 3.82f, 3.90f, 3.98f, 4.08f, 4.20f};
  if (v <= V[0]) return 0;
  for (int i = 1; i < 11; i++)
    if (v < V[i]) return (uint8_t)lroundf((i - 1 + (v - V[i - 1]) / (V[i] - V[i - 1])) * 10);
  return 100;
}

void NodeLogic::setBadges(const Uid* list, uint8_t n) {
  nbadges_ = n > kMaxBadges ? kMaxBadges : n;
  for (uint8_t i = 0; i < nbadges_; i++) badges_[i] = list[i];
}

bool NodeLogic::authorised(uint32_t ms) const { return auth_ && (int32_t)(auth_until_ - ms) > 0; }

bool NodeLogic::offHours() const {
  if (cfg_.open_hour < 0 || cfg_.close_hour < 0 || cfg_.open_hour == cfg_.close_hour || est_) return false;
  const int h = (int)((((int64_t)now_ + cfg_.tz_offset_min * 60) % 86400) / 3600);
  if (cfg_.open_hour < cfg_.close_hour) return h < cfg_.open_hour || h >= cfg_.close_hour;
  return h < cfg_.open_hour && h >= cfg_.close_hour;  // shift that crosses midnight
}

void NodeLogic::header(Record& r, RecordKind k) {
  memset(&r, 0, sizeof r);
  r.kind = (uint8_t)k;
  r.ts = now_;
  r.ts_flags = est_ ? 1 : 0;
  r.power = (uint8_t)((mains_ ? 0x80 : 0) | (batt_pct_ & 0x7F));
  r.battery_mv = (uint16_t)lroundf(batt_v_ * 1000);
  r.temp_cc = isnan(temp_) ? INT16_MIN : (int16_t)lroundf(temp_ * 100);
  r.hum_cp = isnan(hum_) ? 0xFFFF : (uint16_t)lroundf(hum_ * 100);
}

void NodeLogic::emit(Event e, uint8_t ch, const Movement* m, const Uid* uid) {
  Record r;
  header(r, RecordKind::Event);
  r.event = (uint8_t)e;
  r.channel = ch;
  if (m) {
    r.u.ev.before_dg = (int32_t)lroundf(m->before_g * 10);
    r.u.ev.after_dg = (int32_t)lroundf(m->after_g * 10);
    r.u.ev.qty_delta = (int16_t)m->qty_delta;
    r.u.ev.qty_after = (int16_t)m->qty_after;
  }
  if (uid && uid->len) { memcpy(r.u.ev.uid, uid->b, 7); r.u.ev.uid_len = uid->len; }
  if (sink_) sink_(ctx_, r);
}

void NodeLogic::emitBoot() { emit(Event::Boot, 0, nullptr, nullptr); }

void NodeLogic::onSample(uint8_t i, int32_t raw, uint32_t ms) {
  if (i >= kChannels || !on_[i]) return;
  BinChannel& c = ch_[i];
  Movement m;
  const bool done = c.sample(raw, temp_, m);

  if (c.faulty() && !was_faulty_[i]) emit(Event::SensorFault, i + 1, nullptr, nullptr);
  if (!c.faulty() && was_faulty_[i]) emit(Event::SensorRecovered, i + 1, nullptr, nullptr);
  was_faulty_[i] = c.faulty();
  if (c.overloaded() && !was_over_[i]) { emit(Event::Overload, i + 1, nullptr, nullptr); alarm_until_ = ms + 5000; }
  was_over_[i] = c.overloaded();

  const bool ok = authorised(ms) || !cfg_.require_badge;
  if (c.fastDrop() && !ok && !alarm(ms)) alarm_until_ = (ms + 5000) | 1;
  if (!done) return;

  Event e = m.type;
  if (e == Event::StockRemoved) {
    const int32_t taken = -m.qty_delta;
    if (!ok) e = Event::UnauthRemoval;
    else if (offHours()) e = Event::OffHoursRemoval;
    else if (c.config().bulk_qty > 0 && taken >= c.config().bulk_qty) e = Event::BulkRemoval;
  }
  emit(e, i + 1, &m, authorised(ms) ? &who_ : nullptr);

  if (c.config().unit_weight_g > 0) {
    const int8_t st = m.qty_after <= 0 ? 2 : (m.qty_after <= c.config().min_qty ? 1 : 0);
    if (st > low_state_[i]) emit(st == 2 ? Event::StockOut : Event::StockLow, i + 1, &m, nullptr);
    low_state_[i] = st;
  }
}

void NodeLogic::onMissed(uint8_t i) {
  if (i >= kChannels || !on_[i]) return;
  ch_[i].missed();
  if (ch_[i].faulty() && !was_faulty_[i]) { emit(Event::SensorFault, i + 1, nullptr, nullptr); was_faulty_[i] = true; }
}

void NodeLogic::onBadge(const Uid& uid, uint32_t ms) {
  bool known = false;
  for (uint8_t i = 0; i < nbadges_; i++) known |= badges_[i] == uid;
  if (known) {
    who_ = uid; auth_ = true;
    auth_until_ = ms + cfg_.auth_window_s * 1000;
    alarm_until_ = 0;
  }
  emit(Event::BadgeScan, 0, nullptr, &uid);
}

void NodeLogic::onClimate(float t, float h) {
  temp_ = t; hum_ = h;
  climate_fault_ = false;
  // 1 C and 3 %RH of hysteresis stop an alarm from chattering at the limit
  if (!hot_ && t > cfg_.temp_max_c) { hot_ = true; emit(Event::OverTemperature, 0, nullptr, nullptr); }
  if (!humid_ && h > cfg_.hum_max_pct) { humid_ = true; emit(Event::HighHumidity, 0, nullptr, nullptr); }
  const bool was = hot_ || humid_;
  if (hot_ && t < cfg_.temp_max_c - 1) hot_ = false;
  if (humid_ && h < cfg_.hum_max_pct - 3) humid_ = false;
  if (was && !hot_ && !humid_) emit(Event::EnvNormal, 0, nullptr, nullptr);
}

void NodeLogic::onClimateFault() {
  temp_ = hum_ = NAN_VALUE();
  if (!climate_fault_) { climate_fault_ = true; emit(Event::SensorFault, 0, nullptr, nullptr); }
}

void NodeLogic::onPower(float mains_v, float battery_v, uint32_t ms) {
  batt_v_ = battery_v;
  batt_pct_ = liIonPercent(battery_v);
  const bool present = mains_v > 4.0f;
  if (present == mains_) mains_pending_ = false;
  else if (!mains_pending_) { mains_pending_ = true; mains_lost_ms_ = ms; }
  else if (ms - mains_lost_ms_ >= 200) {  // ignore dips shorter than 200 ms
    mains_ = present; mains_pending_ = false;
    emit(present ? Event::PowerRestored : Event::PowerOutage, 0, nullptr, nullptr);
  }
  if (!mains_ && batt_pct_ <= 15 && !batt_low_) { batt_low_ = true; emit(Event::LowBattery, 0, nullptr, nullptr); }
  if (batt_pct_ > 25) batt_low_ = false;
}

void NodeLogic::emitTelemetry() {
  Record r;
  header(r, RecordKind::Telemetry);
  for (uint8_t i = 0; i < kChannels; i++) {
    BinSample& b = r.u.bins[i];
    if (!on_[i]) continue;
    const BinChannel& c = ch_[i];
    b.raw = c.raw();
    b.net_dg = (int32_t)lroundf(c.weight() * 10);
    b.qty = c.config().unit_weight_g > 0 ? (int16_t)c.quantity() : -1;
    b.flags = (uint8_t)(8 | (c.stable() ? 1 : 0) | (c.faulty() ? 2 : 0) | (c.overloaded() ? 4 : 0));
  }
  if (sink_) sink_(ctx_, r);
}

void NodeLogic::tick(uint32_t ms) {
  if (ticked_ && ms - last_tel_ < cfg_.telemetry_interval_s * 1000) return;
  ticked_ = true;
  last_tel_ = ms;
  emitTelemetry();
}

void isoTime(uint32_t t, char out[21]) {
  // Days-to-civil conversion (proleptic Gregorian), no libc time zone involved
  const uint32_t days = t / 86400, s = t % 86400;
  const uint32_t z = days + 719468, era = z / 146097, doe = z - era * 146097;
  const uint32_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  const uint32_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
  const uint32_t d = doy - (153 * mp + 2) / 5 + 1, mo = mp < 10 ? mp + 3 : mp - 9;
  const uint32_t y = yoe + era * 400 + (mo <= 2 ? 1 : 0);
  snprintf(out, 21, "%04u-%02u-%02uT%02u:%02u:%02uZ", (unsigned)(y % 10000), (unsigned)(mo % 100),
           (unsigned)(d % 100), (unsigned)(s / 3600), (unsigned)(s / 60 % 60), (unsigned)(s % 60));
}

const char* recordTopicSuffix(const Record& r) { return r.kind == (uint8_t)RecordKind::Event ? "events" : "telemetry"; }

namespace {
struct Out {
  char* p; int cap; int n = 0; bool ok = true;
  void f(const char* fmt, ...) __attribute__((format(printf, 2, 3))) {
    if (!ok) return;
    va_list a; va_start(a, fmt);
    const int k = vsnprintf(p + n, cap - n, fmt, a);
    va_end(a);
    if (k < 0 || k >= cap - n) ok = false; else n += k;
  }
  // newlib-nano has no %f: print tenths and hundredths from integers
  void dec(const char* key, long v, int scale) {
    const long a = v < 0 ? -v : v;
    f(scale == 10 ? "\"%s\":%s%ld.%01ld" : "\"%s\":%s%ld.%02ld", key, v < 0 ? "-" : "", a / scale, a % scale);
  }
};
}  // namespace

int recordToJson(const Record& r, const char* id, const char* fw, const NodeLogic* node, uint32_t queued, int rssi,
                 char* buf, int cap) {
  Out o{buf, cap};
  char ts[21];
  isoTime(r.ts, ts);
  o.f("{\"schema\":2,\"device_id\":\"%s\",\"firmware_version\":\"%s\",\"seq\":%lu,\"timestamp\":\"%s\",\"time_estimated\":%s,",
      id, fw, (unsigned long)r.seq, ts, r.ts_flags & 1 ? "true" : "false");
  if (r.kind == (uint8_t)RecordKind::Telemetry) {
    o.f("\"bins\":[");
    bool first = true;
    for (uint8_t i = 0; i < kChannels; i++) {
      const BinSample b = r.u.bins[i];
      if (!(b.flags & 8)) continue;
      o.f("%s{\"channel\":%u,\"raw_adc_counts\":%ld,", first ? "" : ",", i + 1u, (long)b.raw);
      o.dec("net_weight_g", b.net_dg, 10);
      if (b.qty >= 0) o.f(",\"quantity\":%d", b.qty); else o.f(",\"quantity\":null");
      o.f(",\"stable\":%s,\"fault\":%s,\"overload\":%s}", b.flags & 1 ? "true" : "false",
          b.flags & 2 ? "true" : "false", b.flags & 4 ? "true" : "false");
      first = false;
    }
    o.f("],");
  } else {
    o.f("\"event_type\":\"%s\",\"severity\":\"%s\",\"channel\":%u,\"data\":{", eventName((Event)r.event),
        eventSeverity((Event)r.event), r.channel);
    const int32_t b = r.u.ev.before_dg, a = r.u.ev.after_dg;
    if (r.channel && (b || a || r.u.ev.qty_delta)) {
      o.dec("weight_before_g", b, 10); o.f(",");
      o.dec("weight_after_g", a, 10); o.f(",");
      o.dec("delta_weight_g", a - b, 10);
      o.f(",\"quantity_delta\":%d,\"quantity_after\":%d,", r.u.ev.qty_delta, r.u.ev.qty_after);
    }
    if (r.u.ev.uid_len) {
      o.f("\"rfid_uid\":\"");
      for (uint8_t i = 0; i < r.u.ev.uid_len && i < 7; i++) o.f("%02X", r.u.ev.uid[i]);
      o.f("\"},");
    } else o.f("\"rfid_uid\":null},");
  }
  o.f("\"environment\":{");
  if (r.temp_cc != INT16_MIN) o.dec("temperature_c", r.temp_cc, 100); else o.f("\"temperature_c\":null");
  o.f(",");
  if (r.hum_cp != 0xFFFF) o.dec("humidity_pct", r.hum_cp, 100); else o.f("\"humidity_pct\":null");
  o.f("},\"power\":{\"mains_connected\":%s,", r.power & 0x80 ? "true" : "false");
  o.dec("battery_voltage_v", (r.battery_mv + 5) / 10, 100);
  o.f(",\"battery_percentage\":%u},\"link\":{\"rssi_dbm\":%d,\"queued\":%lu}}", r.power & 0x7F, rssi, (unsigned long)queued);
  (void)node;
  return o.ok ? o.n : 0;
}

}  // namespace stocksense
