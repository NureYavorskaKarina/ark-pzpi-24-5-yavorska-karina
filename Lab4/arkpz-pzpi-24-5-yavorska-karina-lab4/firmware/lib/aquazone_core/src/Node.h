// The IoT node: measures, buffers and sends telemetry, executes and confirms
// server commands, keeps the pump safe and waters by itself when offline.
#pragma once

#include <array>
#include <deque>
#include <string>

#include "Config.h"
#include "Measurement.h"
#include "Platform.h"
#include "TelemetryBuffer.h"
#include "WateringController.h"

namespace aquazone {

const char* const kFirmwareVersion = "1.0.0";

struct OutboxItem {
  std::string path;
  std::string body;
};

struct ChannelState {
  Ema moisture;
  FlowMeter flow;
  float lastRaw = 0;
  uint32_t lastLocalRunEndMs = 0;
  bool hadLocalRun = false;
};

class Node {
 public:
  Node(Hal& hal, Transport& transport, Storage& storage, Logger& logger);

  // Loads the stored configuration and applies it.
  void begin();
  // One pass of the main loop; call it as often as possible.
  void loop();
  // Console, BLE and serial commands; returns the answer text.
  std::string handleCommand(const std::string& line);

  const Config& config() const { return config_; }
  bool online() const;
  const WateringController& controller() const { return controller_; }
  const TelemetryBuffer& buffer() const { return buffer_; }
  float moisture(uint8_t channel) const { return channels_[channel - 1].moisture.value(); }
  float levelPercent() const { return levelPercent_; }
  size_t outboxSize() const { return outbox_.size(); }

 private:
  void applyConfig();
  void sample(uint32_t now);
  void report(uint32_t now);
  void sendTelemetry();
  void poll(uint32_t now);
  void deliverOutbox();
  void updateRun(uint32_t now);
  void startRun(const RunRequest& request, uint32_t now);
  void onRunEvent(const RunEvent& event);
  void autonomy(uint32_t now);
  void applyOutputs();
  Measurements measurements() const;
  void noteServer(const HttpResponse& response, uint32_t now);
  std::string statusText() const;
  std::string calibrate(const std::string& channelText, const std::string& point);
  void enqueue(const std::string& path, const std::string& body);
  int readMoistureMedian(uint8_t channel);

  Hal& hal_;
  Transport& transport_;
  Storage& storage_;
  Logger& logger_;
  Config config_;
  WateringController controller_;
  TelemetryBuffer buffer_;
  std::array<ChannelState, kMaxChannels> channels_;
  std::deque<OutboxItem> outbox_;
  float levelPercent_ = 0;
  bool levelValid_ = false;
  uint32_t lastSampleMs_ = 0;
  uint32_t lastReportMs_ = 0;
  uint32_t lastPollMs_ = 0;
  uint32_t lastServerOkMs_ = 0;
  bool everOnline_ = false;
  int64_t runStartedUnixMs_ = 0;
  // Packet waiting for confirmation: resent with the same id after a failure.
  std::string pendingPacketId_;
  size_t pendingCount_ = 0;
  uint32_t packetSequence_ = 0;
  uint32_t bootId_ = 0;
};

}  // namespace aquazone
