// Host tests for the portable firmware core. Run with: make test
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <random>
#include <string>
#include <vector>

#include "node_logic.h"
using namespace stocksense;

static int checks = 0, failures = 0;
#define CHECK(x) do { checks++; if (!(x)) { failures++; printf("  FAIL %s:%d  %s\n", __FILE__, __LINE__, #x); } } while (0)

static std::mt19937 rng(42);
static double gauss(double s) { return std::normal_distribution<double>(0, s)(rng); }

// Load cell + HX711: 859 counts/g on a 5 kg cell, 0.15 g rms noise
struct Cell {
  double cpg = 859, offset = 84210, grams = 0, noise_g = 0.15;
  int32_t read() { return (int32_t)lround(offset + (grams + gauss(noise_g)) * cpg); }
};
static ChannelConfig cfgFor(const Cell& c, float unit, float cap = 5000) {
  ChannelConfig k; k.counts_per_g = (float)c.cpg; k.tare_counts = (int32_t)c.offset; k.unit_weight_g = unit; k.capacity_g = cap; return k;
}
static std::vector<Movement> run(BinChannel& b, Cell& c, int n) {
  std::vector<Movement> v; Movement m;
  while (n--) if (b.sample(c.read(), 25, m)) v.push_back(m);
  return v;
}

static void filters() {
  Median5 m; for (int i = 0; i < 5; i++) m.push(10);
  CHECK(m.push(9999) == 10);
  CHECK(m.push(10) == 10);
  StabilityWindow w(4); for (float x : {1.f, 2.f, 3.f, 4.f}) w.push(x);
  CHECK(w.full() && w.range() == 3 && w.mean() == 2.5f);
}

static void calibration_accuracy() {
  // KPI-HW-01: within 1 % after a two-point calibration, 20 runs x 9 loads
  double worst = 0;
  for (int run_i = 0; run_i < 20; run_i++) {
    Cell c; c.cpg = 859 * (1 + gauss(0.05)); c.offset = gauss(200000);
    BinChannel b; b.configure(ChannelConfig());
    c.grams = 320; run(b, c, 60);           // empty bin on the platform
    CHECK(b.tare());
    run(b, c, 30); c.grams = 320 + 2000; run(b, c, 60);
    CHECK(b.calibrate(2000));
    for (double g : {50., 100., 250., 500., 1000., 2000., 3000., 4000., 4600.}) {
      c.grams = 320 + g; run(b, c, 60);
      worst = fmax(worst, fabs(b.weight() - g) / g * 100);
    }
  }
  printf("  worst weight error over 180 points: %.3f %%\n", worst);
  CHECK(worst < 1.0);
  BinChannel b; Cell c; b.configure(ChannelConfig()); run(b, c, 30); b.tare(); run(b, c, 30);
  CHECK(!b.calibrate(2000));   // reference mass missing
  CHECK(!b.calibrate(-5));
}

static void movements() {
  Cell c; BinChannel b; b.configure(cfgFor(c, 65)); c.grams = 1950;
  CHECK(run(b, c, 40).empty());
  CHECK(b.quantity() == 30);
  c.grams = 650; auto v = run(b, c, 30);
  CHECK(v.size() == 1 && v[0].type == Event::StockRemoved && v[0].qty_delta == -20 && v[0].qty_after == 10);
  c.grams = 715; v = run(b, c, 30);
  CHECK(v.size() == 1 && v[0].type == Event::StockAdded && v[0].qty_delta == 1);
  // Somebody leans on the shelf and lets go: no stock event
  for (int i = 0; i < 12; i++) { c.grams = 715 + (i % 2 ? 900 : 300); CHECK(run(b, c, 1).empty()); }
  c.grams = 715; v = run(b, c, 40);
  CHECK(v.empty());
  CHECK(b.quantity() == 11);
}

static void vibration_and_spikes() {
  Cell c; c.noise_g = 1.5; BinChannel b; b.configure(cfgFor(c, 20)); c.grams = 1000;
  int ev = 0; Movement m;
  for (int i = 0; i < 20000; i++) {  // 33 minutes next to a running machine
    int32_t r = c.read();
    if (i % 97 == 0) r += 400000;    // electrical spike
    ev += b.sample(r, 25, m);
  }
  CHECK(ev == 0); CHECK(b.quantity() == 50);
}

static void slow_pilferage() {
  Cell c; BinChannel b; b.configure(cfgFor(c, 10)); c.grams = 2000; run(b, c, 40);
  int moved = 0;
  for (int i = 0; i < 4000; i++) { c.grams -= 0.05; for (auto& m : run(b, c, 1)) moved += m.qty_delta; }
  run(b, c, 40);
  CHECK(moved <= -18);                       // 20 units taken in tiny steps
  CHECK(abs(b.quantity() - 180) <= 1);
}

static void creep_is_not_stock() {
  Cell c; BinChannel b; b.configure(cfgFor(c, 50)); c.grams = 3000; run(b, c, 40);
  int ev = 0; for (int i = 0; i < 36000; i++) { c.grams += 9.0 / 36000; ev += run(b, c, 1).size(); }  // 0.3 % in 1 h
  CHECK(ev == 0); CHECK(b.quantity() == 60);
}

static void faults() {
  Cell c; BinChannel b; b.configure(cfgFor(c, 65)); c.grams = 650; run(b, c, 30);
  Movement m; for (int i = 0; i < 6; i++) CHECK(!b.sample(BinChannel::kAdcMax, 25, m));
  CHECK(b.faulty()); CHECK(b.quantity() == 10);
  CHECK(run(b, c, 30).empty()); CHECK(!b.faulty());
  for (int i = 0; i < 10; i++) b.missed();
  CHECK(b.faulty());
  c.grams = 5600; run(b, c, 40); CHECK(b.overloaded());
}

// ---------------------------------------------------------------- flash queue
struct Nor : FlashDevice {
  std::vector<uint8_t> m; long budget = -1; bool illegal = false;  // budget: bytes until power is cut
  explicit Nor(uint32_t n) : m(n, 0xFF) {}
  uint32_t size() const override { return (uint32_t)m.size(); }
  bool read(uint32_t a, void* d, uint32_t l) override { memcpy(d, &m[a], l); return true; }
  bool write(uint32_t a, const void* s, uint32_t l) override {
    const uint8_t* p = (const uint8_t*)s;
    for (uint32_t i = 0; i < l; i++) {
      if (budget == 0) return false;
      if (budget > 0) budget--;
      if (p[i] & ~m[a + i]) illegal = true;   // tried to set a bit without erasing
      m[a + i] &= p[i];
    }
    return true;
  }
  bool eraseSector(uint32_t a) override { if (budget == 0) return false; memset(&m[a], 0xFF, 4096); return true; }
};
static Record rec(int v) { Record r; memset(&r, 0, sizeof r); r.kind = 1; r.ts = 1700000000 + v; return r; }

static void queue_basic() {
  Nor f(704 * 1024); FlashQueue q(f); CHECK(q.begin());
  printf("  guaranteed offline capacity: %u records\n", q.guaranteedCapacity());
  CHECK(q.guaranteedCapacity() >= 10000);   // KPI-FW-03, PR-PERF-04
  for (int i = 0; i < 10000; i++) { Record r = rec(i); CHECK(q.push(r)); }
  CHECK(q.pending() == 10000 && q.dropped() == 0);
  FlashQueue q2(f); CHECK(q2.begin()); CHECK(q2.pending() == 10000);  // survives a reboot
  Record r; uint32_t s;
  for (int i = 0; i < 10000; i++) { bool ok = q2.peek(0, r, s) && r.ts == 1700000000u + i && q2.ack(s); CHECK(ok); if (!ok) break; }
  CHECK(q2.pending() == 0); CHECK(!q2.peek(0, r, s)); CHECK(!f.illegal);
}

static void queue_overflow_keeps_newest() {
  Nor f(4 * 4096); FlashQueue q(f); q.begin();
  for (int i = 0; i < 1000; i++) { Record r = rec(i); q.push(r); }
  CHECK(q.pending() + q.dropped() == 1000);
  CHECK(q.pending() >= q.guaranteedCapacity());
  Record r; uint32_t s; CHECK(q.peek(q.pending() - 1, r, s) && r.ts == 1700000999u);
  CHECK(q.peek(0, r, s) && r.ts == 1700000000u + q.dropped());
}

static void queue_out_of_order_ack() {
  Nor f(4 * 4096); FlashQueue q(f); q.begin();
  for (int i = 0; i < 10; i++) { Record r = rec(i); q.push(r); }
  Record r; uint32_t a, b, c; q.peek(0, r, a); q.peek(1, r, b); q.peek(2, r, c);
  CHECK(q.ack(b)); CHECK(q.ack(a)); CHECK(!q.ack(a));
  CHECK(q.peek(0, r, c) && r.ts == 1700000002u); CHECK(q.pending() == 8);
}

static void queue_power_cuts() {
  // Cut the power after every possible byte count while pushing: nothing that
  // was confirmed may be lost, duplicated or corrupted.
  int trials = 0;
  for (long cut = 0; cut < 3000; cut += 7, trials++) {
    Nor f(3 * 4096); uint32_t confirmed = 0;
    { FlashQueue q(f); q.begin(); f.budget = cut;
      for (int i = 0; i < 60; i++) { Record r = rec(i); if (!q.push(r)) break; confirmed++; } }
    f.budget = -1;
    FlashQueue q(f); CHECK(q.begin());
    bool good = q.pending() == confirmed || q.pending() == confirmed + 1;
    Record r; uint32_t s;
    for (uint32_t i = 0; i < q.pending() && good; i++) good = q.peek(i, r, s) && r.ts == 1700000000u + i;
    Record n = rec(777); good = good && q.push(n) && q.peek(q.pending() - 1, r, s) && r.ts == 1700000777u && !f.illegal;
    CHECK(good);
  }
  printf("  %d power cuts survived\n", trials);
}

static void queue_random_model() {
  Nor f(6 * 4096); FlashQueue* q = new FlashQueue(f); q->begin();
  std::vector<uint32_t> model; uint32_t next = 1;
  for (int step = 0; step < 30000; step++) {
    const int op = rng() % 100;
    if (op < 50) { Record r = rec(0); uint32_t before = q->dropped(); q->push(r); model.push_back(next++); uint32_t d = q->dropped() - before; model.erase(model.begin(), model.begin() + d); }
    else if (op < 99 && !model.empty()) { uint32_t i = rng() % std::min<size_t>(model.size(), 8); Record r; uint32_t s; bool ok = q->peek(i, r, s) && r.seq == model[i] && q->ack(s); CHECK(ok); if (!ok) break; model.erase(model.begin() + i); }
    else if (op == 99) { delete q; q = new FlashQueue(f); q->begin(); q->setNextSeq(next); }
    if (q->pending() != model.size()) { CHECK(q->pending() == model.size()); break; }
  }
  CHECK(!f.illegal); delete q;
}

// ---------------------------------------------------------------- node logic
struct Log { std::vector<Record> r; int count(Event e) { int n = 0; for (auto& x : r) n += x.kind == 2 && x.event == (uint8_t)e; return n; } };
static void sink(void* c, Record& r) { r.seq = (uint32_t)((Log*)c)->r.size() + 1; ((Log*)c)->r.push_back(r); }
struct Rig {
  Log log; NodeLogic n; Cell c; uint32_t ms = 1000;
  Rig(float unit = 65, int min_qty = 5, int bulk = 15) {
    n.begin(sink, &log); ChannelConfig k = cfgFor(c, unit); k.min_qty = min_qty; k.bulk_qty = bulk; n.channel(0).configure(k);
    n.setClock(1767250800, false);  // 2026-01-01 12:30 in Colombo
    Uid u; u.len = 4; u.b[0] = 0xA4; n.setBadges(&u, 1);
    n.onPower(5.0f, 4.1f, ms); n.onClimate(28, 60);
  }
  void go(double g, int k = 30) { c.grams = g; while (k--) { ms += 100; n.onSample(0, c.read(), ms); } }
  void badge(uint8_t first) { Uid u; u.len = 4; u.b[0] = first; n.onBadge(u, ms); }
};

static void who_took_it() {
  Rig r; r.go(1950, 40);
  r.badge(0xA4); r.go(1820);
  CHECK(r.log.count(Event::StockRemoved) == 1 && r.log.count(Event::UnauthRemoval) == 0);
  CHECK(r.log.r.back().u.ev.uid_len == 4);
  r.go(1820, 320);                 // the 30 s window runs out
  CHECK(!r.n.alarm(r.ms)); r.go(1690);
  CHECK(r.log.count(Event::UnauthRemoval) == 1); CHECK(r.n.alarm(r.ms));
  r.badge(0xFF); CHECK(!r.n.authorised(r.ms));   // unknown card does not help
  r.badge(0xA4); CHECK(!r.n.alarm(r.ms)); r.go(650);
  CHECK(r.log.count(Event::BulkRemoval) == 1);
  r.badge(0xA4); r.go(260); CHECK(r.log.count(Event::StockLow) == 1);
  r.badge(0xA4); r.go(195); CHECK(r.log.count(Event::StockLow) == 1);   // announced once
  r.badge(0xA4); r.go(0); CHECK(r.log.count(Event::StockOut) == 1);
  r.go(1950); CHECK(r.log.count(Event::StockAdded) == 1);
}

static void off_hours() {
  Rig r; NodeConfig c; c.open_hour = 8; c.close_hour = 20; r.n.setConfig(c); r.go(1950, 40);
  r.badge(0xA4); r.go(1885); CHECK(r.log.count(Event::OffHoursRemoval) == 0);
  r.n.setClock(1767250800 + 10 * 3600, false);
  r.badge(0xA4); r.go(1820); CHECK(r.log.count(Event::OffHoursRemoval) == 1);
}

static void alarm_speed() {
  // KPI-FW-02: time from the weight leaving to the alarm output, 80 Hz mode
  Rig r; r.n.channel(0).setSampleRate(80); r.c.grams = 1950;
  for (int i = 0; i < 200; i++) { r.ms += 12; r.n.onSample(0, r.c.read(), r.ms); }
  CHECK(!r.n.alarm(r.ms));
  r.c.grams = 1300; const uint32_t t0 = r.ms; while (!r.n.alarm(r.ms) && r.ms - t0 < 2000) { r.ms += 12; r.n.onSample(0, r.c.read(), r.ms); }
  printf("  local alarm after %u ms (80 Hz)\n", r.ms - t0);
  CHECK(r.ms - t0 <= 100);
}

static void power_and_climate() {
  Rig r; r.n.onPower(0, 4.1f, 5000); r.n.onPower(5, 4.1f, 5100); CHECK(r.log.count(Event::PowerOutage) == 0);  // short dip
  r.n.onPower(0.3f, 4.0f, 6000); r.n.onPower(0.3f, 4.0f, 6250); CHECK(r.log.count(Event::PowerOutage) == 1);
  r.n.onPower(0, 3.45f, 7000); r.n.onPower(0, 3.44f, 7100); CHECK(r.log.count(Event::LowBattery) == 1);
  r.n.onPower(5, 3.6f, 8000); r.n.onPower(5, 3.6f, 8300); CHECK(r.log.count(Event::PowerRestored) == 1);
  r.n.onClimate(35.5f, 60); r.n.onClimate(34.8f, 60); r.n.onClimate(35.5f, 60); CHECK(r.log.count(Event::OverTemperature) == 1);
  r.n.onClimate(33, 60); CHECK(r.log.count(Event::EnvNormal) == 1);
  r.n.onClimateFault(); r.n.onClimateFault(); CHECK(r.log.count(Event::SensorFault) == 1);
  CHECK(liIonPercent(4.2f) == 100 && liIonPercent(3.0f) == 0 && liIonPercent(3.77f) == 50);
}

static void json() {
  char ts[21]; isoTime(1793025000, ts); CHECK(std::string(ts) == "2026-10-26T14:30:00Z");
  isoTime(951782400, ts); CHECK(std::string(ts) == "2000-02-29T00:00:00Z");
  Rig r; r.go(1950, 40); r.log.r.clear(); r.n.emitTelemetry(); r.go(650);
  char b[768]; int n = recordToJson(r.log.r[0], "SS-0001", "1.0.0", &r.n, 3, -61, b, sizeof b);
  CHECK(n > 0 && strstr(b, "\"quantity\":30") && strstr(b, "\"temperature_c\":28.00") && strstr(b, "\"queued\":3"));
  n = recordToJson(r.log.r[1], "SS-0001", "1.0.0", &r.n, 3, -61, b, sizeof b);
  CHECK(n > 0 && strstr(b, "ANOMALY_UNAUTHENTICATED_REMOVAL") && strstr(b, "\"delta_weight_g\":-1") && strstr(b, "\"quantity_delta\":-20"));
  CHECK(recordToJson(r.log.r[0], "SS-0001", "1.0.0", &r.n, 3, -61, b, 50) == 0);
}

int main() {
  struct { const char* n; void (*f)(); } T[] = {
      {"filters", filters}, {"calibration accuracy", calibration_accuracy}, {"stock movements", movements},
      {"vibration and spikes", vibration_and_spikes}, {"slow pilferage", slow_pilferage}, {"load-cell creep", creep_is_not_stock},
      {"sensor faults", faults}, {"queue: 10,000 records", queue_basic}, {"queue: overflow", queue_overflow_keeps_newest},
      {"queue: out-of-order ack", queue_out_of_order_ack}, {"queue: power cuts", queue_power_cuts}, {"queue: random model", queue_random_model},
      {"who took it", who_took_it}, {"off-hours removal", off_hours}, {"alarm speed", alarm_speed}, {"power and climate", power_and_climate}, {"json", json}};
  for (auto& t : T) { int f0 = failures; printf("%s\n", t.n); t.f(); printf("  %s\n", failures == f0 ? "ok" : "FAILED"); }
  printf("\n%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
