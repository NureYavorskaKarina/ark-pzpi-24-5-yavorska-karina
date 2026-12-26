#include "TelemetryBuffer.h"

#include <algorithm>

namespace aquazone {

const char* toString(SensorKind kind) {
  switch (kind) {
    case SensorKind::Moisture: return "moisture";
    case SensorKind::Flow: return "flow";
    case SensorKind::Level: return "level";
  }
  return "?";
}

void TelemetryBuffer::push(const Reading& reading) {
  size_t capacity = data_.size();
  if (size_ == capacity) {  // overwrite the oldest one
    data_[head_] = reading;
    head_ = (head_ + 1) % capacity;
    ++dropped_;
    return;
  }
  data_[(head_ + size_) % capacity] = reading;
  ++size_;
}

std::vector<Reading> TelemetryBuffer::peek(size_t maxCount) const {
  std::vector<Reading> batch;
  size_t count = std::min(maxCount, size_);
  batch.reserve(count);
  for (size_t i = 0; i < count; ++i) batch.push_back(data_[(head_ + i) % data_.size()]);
  return batch;
}

void TelemetryBuffer::commit(size_t count) {
  count = std::min(count, size_);
  head_ = (head_ + count) % data_.size();
  size_ -= count;
}

}  // namespace aquazone
