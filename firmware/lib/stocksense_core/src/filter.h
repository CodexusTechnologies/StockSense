// Two-stage noise filter: 5-sample median (kills impulse spikes) followed by an
// exponential moving average that speeds up when the load really changes.
#pragma once
#include <stdint.h>

namespace stocksense {

class Median5 {
 public:
  void reset() { n_ = 0; i_ = 0; }
  float push(float v);

 private:
  float buf_[5] = {0};
  uint8_t n_ = 0, i_ = 0;
};

class AdaptiveEma {
 public:
  // slow: smoothing while the load is steady. fast: smoothing during a step change.
  AdaptiveEma(float slow = 0.15f, float fast = 0.6f) : slow_(slow), fast_(fast) {}
  void reset() { primed_ = false; }
  float push(float v, float step);
  float value() const { return y_; }

 private:
  float slow_, fast_, y_ = 0;
  bool primed_ = false;
};

// Fixed window used to decide whether the platform has stopped moving.
class StabilityWindow {
 public:
  static constexpr uint8_t kMax = 48;
  explicit StabilityWindow(uint8_t size = 6) { resize(size); }
  void resize(uint8_t size) { size_ = size < 2 ? 2 : (size > kMax ? kMax : size); reset(); }
  void reset() { n_ = 0; i_ = 0; }
  void push(float v);
  bool full() const { return n_ == size_; }
  float range() const;
  float mean() const;

 private:
  float buf_[kMax] = {0};
  uint8_t size_ = 6, n_ = 0, i_ = 0;
};

}  // namespace stocksense
