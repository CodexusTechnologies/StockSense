#include "flash_queue.h"

#include <stddef.h>
#include <string.h>

namespace stocksense {

static constexpr uint8_t kFree = 0xFF, kWritten = 0x7F, kAcked = 0x00;
static constexpr uint32_t kPerSector = FlashQueue::kSector / FlashQueue::kRec;

uint16_t crc16(const void* data, uint32_t len) {  // CRC-16/CCITT-FALSE
  const uint8_t* p = (const uint8_t*)data;
  uint16_t c = 0xFFFF;
  while (len--) {
    c ^= (uint16_t)(*p++) << 8;
    for (int i = 0; i < 8; i++) c = c & 0x8000 ? (uint16_t)((c << 1) ^ 0x1021) : (uint16_t)(c << 1);
  }
  return c;
}

static uint16_t sealOf(const Record& r) {
  const uint32_t off = offsetof(Record, seq);
  return crc16((const uint8_t*)&r + off, sizeof(Record) - off);
}

bool FlashQueue::valid(const Record& r) const {
  return (r.kind == 1 || r.kind == 2) && r.crc == sealOf(r);
}

bool FlashQueue::begin() {
  slots_ = dev_.size() / kRec;
  slots_ -= slots_ % kPerSector;
  head_ = tail_ = pending_ = 0;
  if (slots_ < 2 * kPerSector) return false;

  // Head is one past the record with the highest sequence number.
  uint32_t best = 0; bool any = false; Record r;
  uint32_t oldest = 0xFFFFFFFF, oldest_slot = 0;
  Record chunk[8];  // fewer, larger flash reads keep boot fast
  for (uint32_t s = 0; s < slots_; s++) {
    if (s % 8 == 0 && !dev_.read(s * kRec, chunk, sizeof chunk)) return false;
    r = chunk[s % 8];
    if (r.state == kFree || !valid(r)) continue;
    if (!any || r.seq > best) { best = r.seq; head_ = (s + 1) % slots_; any = true; }
    if (r.state == kWritten) {
      pending_++;
      if (r.seq < oldest) { oldest = r.seq; oldest_slot = s; }
    }
  }
  if (any && best >= seq_) seq_ = best + 1;
  tail_ = pending_ ? oldest_slot : head_;

  // A write that was cut short leaves a dirty slot at head: step over it.
  for (uint32_t n = 0; n < kPerSector && head_ % kPerSector != 0; n++) {
    if (!dev_.read(head_ * kRec, &r, kRec)) return false;
    const uint8_t* b = (const uint8_t*)&r;
    bool blank = true;
    for (uint32_t i = 0; i < kRec; i++) if (b[i] != 0xFF) { blank = false; break; }
    if (blank) break;
    head_ = (head_ + 1) % slots_;
  }
  if (!pending_) tail_ = head_;
  return true;
}

bool FlashQueue::push(Record& r) {
  if (!slots_) return false;
  if (head_ % kPerSector == 0) {  // entering a new sector: make room first
    Record old;
    uint32_t lost = 0;
    for (uint32_t i = 0; i < kPerSector; i++) {
      if (!dev_.read((head_ + i) * kRec, &old, kRec)) return false;
      if (old.state == kWritten && valid(old)) lost++;
    }
    if (!dev_.eraseSector(head_ * kRec)) return false;
    if (lost) {
      pending_ -= lost; dropped_ += lost;
      tail_ = (head_ + kPerSector) % slots_;
    }
  }
  r.seq = seq_;
  r.crc = sealOf(r);
  r.state = kFree;  // body first, state byte last: a cut in between is harmless
  const uint32_t addr = head_ * kRec;
  if (!dev_.write(addr, &r, kRec)) return false;
  const uint8_t st = kWritten;
  if (!dev_.write(addr, &st, 1)) return false;
  r.state = kWritten;
  if (!pending_) tail_ = head_;
  head_ = (head_ + 1) % slots_;
  seq_++; pending_++;
  return true;
}

bool FlashQueue::peek(uint32_t i, Record& out, uint32_t& slot) {
  if (i >= pending_) return false;
  uint32_t s = tail_;
  for (uint32_t n = 0; n < slots_; n++, s = (s + 1) % slots_) {
    if (!dev_.read(s * kRec, &out, kRec)) return false;
    if (out.state != kWritten || !valid(out)) continue;
    if (i-- == 0) { slot = s; return true; }
  }
  return false;
}

bool FlashQueue::ack(uint32_t slot) {
  Record r;
  if (slot >= slots_ || !dev_.read(slot * kRec, &r, kRec)) return false;
  if (r.state != kWritten) return false;
  const uint8_t st = kAcked;
  if (!dev_.write(slot * kRec, &st, 1)) return false;
  pending_--;
  // Move the tail past everything already acknowledged.
  while (pending_ && tail_ != head_) {
    if (!dev_.read(tail_ * kRec, &r, kRec)) return false;
    if (r.state == kWritten && valid(r)) break;
    tail_ = (tail_ + 1) % slots_;
  }
  if (!pending_) tail_ = head_;
  return true;
}

}  // namespace stocksense
