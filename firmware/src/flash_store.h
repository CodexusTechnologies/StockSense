// The offline queue on the "queue" partition, guarded for use from both cores.
#pragma once
#include <flash_queue.h>

namespace store {
bool begin();
bool push(stocksense::Record& r);
bool peek(uint32_t i, stocksense::Record& r, uint32_t& slot);
bool ack(uint32_t slot);
uint32_t pending();
uint32_t dropped();
uint32_t capacity();
}  // namespace store
