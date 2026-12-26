// Interfaces between the device logic and the platform.
//
// The ESP32 firmware implements them with Arduino APIs (GPIO, ADC, WiFi,
// HTTPClient, Preferences); the host simulator implements them with a soil
// model, POSIX sockets and a file. The logic in Node is the same for both.
#pragma once

#include <cstdint>
#include <string>

namespace aquazone {

class Hal {
 public:
  virtual ~Hal() = default;
  virtual uint32_t millis() = 0;
  virtual int64_t unixTimeMs() = 0;  // 0 until the clock is synchronized
  virtual void setUnixTimeMs(int64_t unixMs) = 0;
  virtual int readMoistureRaw(uint8_t channel) = 0;  // ADC 0..4095
  virtual float readTankDistanceCm() = 0;            // NAN if no echo
  virtual uint32_t takeFlowPulses(uint8_t channel) = 0;
  virtual void setValve(uint8_t channel, bool open) = 0;
  virtual void setPump(bool on) = 0;
  virtual bool takeStopButton() = 0;  // true once per press
  virtual void restart() = 0;
  virtual uint32_t random32() = 0;  // makes packet ids unique across reboots
};

struct HttpResponse {
  int status = 0;  // HTTP status or a negative network error
  std::string body;
  bool reachedServer() const { return status > 0; }
  bool ok() const { return status >= 200 && status < 300; }
};

class Transport {
 public:
  virtual ~Transport() = default;
  virtual void configure(const std::string& baseUrl, const std::string& deviceToken) = 0;
  virtual HttpResponse send(const char* method, const std::string& path,
                            const std::string& body) = 0;
};

class Storage {
 public:
  virtual ~Storage() = default;
  virtual bool load(std::string& text) = 0;
  virtual bool save(const std::string& text) = 0;
};

class Logger {
 public:
  virtual ~Logger() = default;
  virtual void log(const std::string& line) = 0;
};

}  // namespace aquazone
