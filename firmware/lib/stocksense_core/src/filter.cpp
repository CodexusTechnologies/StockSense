#include "filter.h"

#include <math.h>

namespace stocksense {

float Median5::push(float v) {
  buf_[i_] = v;
  i_ = (i_ + 1) % 5;
  if (n_ < 5) n_++;
  float s[5];
  for (uint8_t k = 0; k < n_; k++) {  // insertion sort, at most five values
    float x = buf_[k];
    int8_t j = (int8_t)k - 1;
    while (j >= 0 && s[j] > x) { s[j + 1] = s[j]; j--; }
    s[j + 1] = x;
  }
  return s[n_ / 2];
}

float AdaptiveEma::push(float v, float step) {
  if (!primed_) { primed_ = true; return y_ = v; }
  const float a = fabsf(v - y_) > step ? fast_ : slow_;
  return y_ += a * (v - y_);
}

void StabilityWindow::push(float v) {
  buf_[i_] = v;
  i_ = (i_ + 1) % size_;
  if (n_ < size_) n_++;
}

float StabilityWindow::range() const {
  if (!n_) return 0;
  float lo = buf_[0], hi = buf_[0];
  for (uint8_t k = 1; k < n_; k++) {
    if (buf_[k] < lo) lo = buf_[k];
    if (buf_[k] > hi) hi = buf_[k];
  }
  return hi - lo;
}

float StabilityWindow::mean() const {
  float s = 0;
  for (uint8_t k = 0; k < n_; k++) s += buf_[k];
  return n_ ? s / n_ : 0;
}

}  // namespace stocksense
