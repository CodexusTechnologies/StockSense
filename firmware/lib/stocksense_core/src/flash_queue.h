// Power-fail-safe FIFO on raw NOR flash.
//
// 64-byte records, 64 per 4 KB sector. Flash bits can only go 1 -> 0 without an
// erase, so a record moves through states by clearing bits:
//   0xFF free -> 0x7F written -> 0x00 acknowledged
// When the ring is full the oldest sector is erased, so new data always wins.
#pragma once
#include <stdint.h>

namespace stocksense {

struct FlashDevice {
  virtual ~FlashDevice() {}
  virtual uint32_t size() const = 0;
  virtual bool read(uint32_t addr, void* dst, uint32_t len) = 0;
  virtual bool write(uint32_t addr, const void* src, uint32_t len) = 0;
  virtual bool eraseSector(uint32_t addr) = 0;
};

enum class RecordKind : uint8_t { Telemetry = 1, Event = 2 };

#pragma pack(push, 1)
struct BinSample {
  int32_t raw;
  int32_t net_dg;  // net weight, 0.1 g
  int16_t qty;     // -1 = no item assigned
  uint8_t flags;   // bit0 stable, bit1 fault, bit2 overload, bit3 present
};
struct Record {
  uint8_t state;      // managed by FlashQueue
  uint8_t kind;       // RecordKind
  uint16_t crc;       // over everything after this field
  uint32_t seq;
  uint32_t ts;        // unix seconds
  uint8_t ts_flags;   // bit0: clock was estimated after an offline reboot
  uint8_t channel;    // events: 1..3, 0 = whole node
  uint8_t event;      // Event code
  uint8_t power;      // bit7 mains present, bits0..6 battery percent
  uint16_t battery_mv;
  int16_t temp_cc;    // 0.01 C, INT16_MIN = no sensor
  uint16_t hum_cp;    // 0.01 %RH
  union {
    BinSample bins[3];                       // telemetry
    struct {                                 // event
      int32_t before_dg, after_dg;
      int16_t qty_delta, qty_after;
      uint8_t uid[7], uid_len;
    } ev;
    uint8_t body[33];
  } u;
  uint8_t reserved[9];
};
#pragma pack(pop)
static_assert(sizeof(Record) == 64, "Record must be exactly 64 bytes");

class FlashQueue {
 public:
  static constexpr uint32_t kSector = 4096, kRec = sizeof(Record);
  explicit FlashQueue(FlashDevice& dev) : dev_(dev) {}

  // Rebuild head/tail after a reboot. Torn writes are skipped.
  bool begin();
  // Assigns r.seq, seals and stores the record.
  bool push(Record& r);
  // Read the i-th oldest unacknowledged record (0 = oldest).
  bool peek(uint32_t i, Record& out, uint32_t& slot);
  bool ack(uint32_t slot);
  uint32_t pending() const { return pending_; }
  uint32_t capacity() const { return slots_; }
  // Records that can always be held, whatever the write position.
  uint32_t guaranteedCapacity() const { return slots_ - kSector / kRec; }
  uint32_t dropped() const { return dropped_; }
  uint32_t nextSeq() const { return seq_; }
  void setNextSeq(uint32_t s) { if (s > seq_) seq_ = s; }

 private:
  bool valid(const Record& r) const;
  FlashDevice& dev_;
  uint32_t slots_ = 0, head_ = 0, tail_ = 0, pending_ = 0, dropped_ = 0, seq_ = 1;
};

uint16_t crc16(const void* data, uint32_t len);

}  // namespace stocksense
