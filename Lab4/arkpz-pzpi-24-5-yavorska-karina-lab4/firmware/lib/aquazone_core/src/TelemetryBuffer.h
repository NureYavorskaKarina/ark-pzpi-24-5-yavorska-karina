// Ring buffer of readings that waits for the server.
//
// Readings stay in the buffer until the server confirms the packet, so a lost
// connection loses no data. When the buffer is full, the oldest reading is
// dropped and counted. 2600 readings cover 24 hours of 9 readings every 5 minutes.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace aquazone {

enum class SensorKind : uint8_t { Moisture, Flow, Level };

const char* toString(SensorKind kind);

struct Reading {
  int64_t timeMs = 0;  // Unix time in ms; 0 if the clock is not synchronized
  float value = 0;
  uint8_t channel = 0;  // 0 for the tank level
  SensorKind kind = SensorKind::Moisture;
};

class TelemetryBuffer {
 public:
  explicit TelemetryBuffer(size_t capacity = 2600) : data_(capacity) {}

  void push(const Reading& reading);
  // Copies up to ``maxCount`` oldest readings without removing them.
  std::vector<Reading> peek(size_t maxCount) const;
  // Removes ``count`` oldest readings after the server accepted them.
  void commit(size_t count);
  size_t size() const { return size_; }
  size_t capacity() const { return data_.size(); }
  uint32_t dropped() const { return dropped_; }

 private:
  std::vector<Reading> data_;
  size_t head_ = 0;  // index of the oldest reading
  size_t size_ = 0;
  uint32_t dropped_ = 0;
};

}  // namespace aquazone
