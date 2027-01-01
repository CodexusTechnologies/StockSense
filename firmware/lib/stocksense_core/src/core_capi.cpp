// C interface used by the Python node simulator, so simulated nodes run the
// same filtering, event and queue code as the real firmware.
#if !defined(ARDUINO) && !defined(STOCKSENSE_BAREMETAL)
#include <stdlib.h>
#include <string.h>

#include "node_logic.h"
using namespace stocksense;

namespace {
struct RamFlash : FlashDevice {
  uint8_t* mem; uint32_t n;
  explicit RamFlash(uint32_t size) : mem((uint8_t*)malloc(size)), n(size) { memset(mem, 0xFF, size); }
  ~RamFlash() override { free(mem); }
  uint32_t size() const override { return n; }
  bool read(uint32_t a, void* d, uint32_t l) override { if (a + l > n) return false; memcpy(d, mem + a, l); return true; }
  bool write(uint32_t a, const void* s, uint32_t l) override {
    if (a + l > n) return false;
    for (uint32_t i = 0; i < l; i++) mem[a + i] &= ((const uint8_t*)s)[i];  // NOR: bits only clear
    return true;
  }
  bool eraseSector(uint32_t a) override { memset(mem + a, 0xFF, 4096); return true; }
};
struct Sim {
  RamFlash flash; FlashQueue q; NodeLogic node; char id[32]; char fw[16];
  Sim(const char* i, const char* f, uint32_t sz) : flash(sz), q(flash) {
    strncpy(id, i, 31); id[31] = 0; strncpy(fw, f, 15); fw[15] = 0;
    q.begin();
    node.begin([](void* c, Record& r) { ((Sim*)c)->q.push(r); }, this);
  }
};
}  // namespace

extern "C" {
void* ss_new(const char* id, const char* fw, uint32_t flash, uint32_t first_seq) {
  Sim* s = new Sim(id, fw, flash); s->q.setNextSeq(first_seq); return s;
}
void ss_free(void* p) { delete (Sim*)p; }
void ss_channel(void* p, int i, float cpg, int tare, float unit, float cap, int min_qty, int bulk) {
  Sim* s = (Sim*)p; ChannelConfig c;
  c.counts_per_g = cpg; c.tare_counts = tare; c.unit_weight_g = unit; c.capacity_g = cap; c.min_qty = min_qty; c.bulk_qty = bulk;
  s->node.channel(i).configure(c); s->node.enable(i, true);
}
void ss_node(void* p, uint32_t interval, float tmax, float hmax, int open_h, int close_h) {
  Sim* s = (Sim*)p; NodeConfig c = s->node.config();
  c.telemetry_interval_s = interval; c.temp_max_c = tmax; c.hum_max_pct = hmax;
  c.open_hour = (int8_t)open_h; c.close_hour = (int8_t)close_h; s->node.setConfig(c);
}
void ss_badges(void* p, const uint8_t* uids4, int n) {
  Uid u[kMaxBadges]; if (n > kMaxBadges) n = kMaxBadges;
  for (int i = 0; i < n; i++) { memcpy(u[i].b, uids4 + i * 4, 4); u[i].len = 4; }
  ((Sim*)p)->node.setBadges(u, (uint8_t)n);
}
void ss_clock(void* p, uint32_t now) { ((Sim*)p)->node.setClock(now, false); }
void ss_sample(void* p, int i, int raw, uint32_t ms) { ((Sim*)p)->node.onSample(i, raw, ms); }
void ss_badge(void* p, const uint8_t* uid4, uint32_t ms) { Uid u; memcpy(u.b, uid4, 4); u.len = 4; ((Sim*)p)->node.onBadge(u, ms); }
void ss_climate(void* p, float t, float h) { ((Sim*)p)->node.onClimate(t, h); }
void ss_power(void* p, float m, float b, uint32_t ms) { ((Sim*)p)->node.onPower(m, b, ms); }
void ss_tick(void* p, uint32_t ms) { ((Sim*)p)->node.tick(ms); }
void ss_boot(void* p) { ((Sim*)p)->node.emitBoot(); }
int ss_tare(void* p, int i) { return ((Sim*)p)->node.channel(i).tare(); }
int ss_calibrate(void* p, int i, float g) { return ((Sim*)p)->node.channel(i).calibrate(g); }
float ss_weight(void* p, int i) { return ((Sim*)p)->node.channel(i).weight(); }
int ss_qty(void* p, int i) { return ((Sim*)p)->node.channel(i).quantity(); }
int ss_alarm(void* p, uint32_t ms) { return ((Sim*)p)->node.alarm(ms); }
uint32_t ss_pending(void* p) { return ((Sim*)p)->q.pending(); }
uint32_t ss_dropped(void* p) { return ((Sim*)p)->q.dropped(); }
// Encode the i-th waiting record. Returns JSON length, or 0 when there is none.
int ss_peek(void* p, uint32_t i, char* out, int cap, uint32_t* slot, int* is_event, int rssi) {
  Sim* s = (Sim*)p; Record r;
  if (!s->q.peek(i, r, *slot)) return 0;
  *is_event = r.kind == 2;
  return recordToJson(r, s->id, s->fw, &s->node, s->q.pending(), rssi, out, cap);
}
int ss_ack(void* p, uint32_t slot) { return ((Sim*)p)->q.ack(slot); }
}
#endif
