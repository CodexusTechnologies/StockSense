#include "flash_store.h"

#include <Arduino.h>
#include <esp_partition.h>

using namespace stocksense;
namespace {
struct Part : FlashDevice {
  const esp_partition_t* p = nullptr;
  uint32_t size() const override { return p ? p->size : 0; }
  bool read(uint32_t a, void* d, uint32_t l) override { return esp_partition_read_raw(p, a, d, l) == ESP_OK; }
  bool write(uint32_t a, const void* s, uint32_t l) override { return esp_partition_write_raw(p, a, s, l) == ESP_OK; }
  bool eraseSector(uint32_t a) override { return esp_partition_erase_range(p, a, FlashQueue::kSector) == ESP_OK; }
} part;
FlashQueue queue(part);
SemaphoreHandle_t lock;
struct Guard { Guard() { xSemaphoreTake(lock, portMAX_DELAY); } ~Guard() { xSemaphoreGive(lock); } };
}  // namespace

namespace store {
bool begin() {
  lock = xSemaphoreCreateMutex();
  part.p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, (esp_partition_subtype_t)0x40, "queue");
  return part.p && queue.begin();
}
bool push(Record& r) { Guard g; return queue.push(r); }
bool peek(uint32_t i, Record& r, uint32_t& s) { Guard g; return queue.peek(i, r, s); }
bool ack(uint32_t s) { Guard g; return queue.ack(s); }
uint32_t pending() { Guard g; return queue.pending(); }
uint32_t dropped() { Guard g; return queue.dropped(); }
uint32_t capacity() { return queue.guaranteedCapacity(); }
}  // namespace store
