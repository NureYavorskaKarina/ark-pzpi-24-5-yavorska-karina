// Hardware model for the host simulator: soil, tank, valves, flow meters.
//
// Soil moisture of a channel falls at a constant drying rate and rises when
// water flows into the zone: d(theta) = V / (A * d * 10). The ADC value follows
// the sensor's own linear response with noise; sensor 1 differs from the default
// calibration of the node, so it reads wrong until it is calibrated. Faults can be
// injected from the console: leak, clog, empty tank, stuck sensor.
#pragma once

#include <array>
#include <cstdint>
#include <random>
#include <string>

#include "Config.h"
#include "Platform.h"

namespace aquazone {

struct SimZone {
  float moisture = 45;      // %
  // Physical response of this sensor; the node knows it only after calibration.
  float sensorDryRaw = 3000;
  float sensorWetRaw = 1200;
  float dryingPerHour = 0.5f;
  float leakLpm = 0;        // flow through the meter with the valve closed
  float clogFactor = 1;     // 1 = clean, 0.3 = strongly clogged
  bool stuck = false;
  bool valve = false;
  double pulseRemainder = 0;
  uint32_t pulses = 0;
};

class SimulatedHal : public Hal {
 public:
  explicit SimulatedHal(double speed);
  // The model reads channel settings (area, flow, pulses per litre, tank) of the node.
  void attach(const Config& config) { config_ = &config; }

  uint32_t millis() override;
  int64_t unixTimeMs() override;
  void setUnixTimeMs(int64_t) override {}  // the host clock is already correct
  int readMoistureRaw(uint8_t channel) override;
  float readTankDistanceCm() override;
  uint32_t takeFlowPulses(uint8_t channel) override;
  void setValve(uint8_t channel, bool open) override;
  void setPump(bool on) override { pump_ = on; }
  bool takeStopButton() override;
  void restart() override;
  uint32_t random32() override { return static_cast<uint32_t>(random_()); }

  // Advances the physical model to the current time.
  void step();
  // Console commands of the simulator: "sim ..." lines.
  std::string command(const std::string& line);
  bool restartRequested() const { return restartRequested_; }

 private:
  const Config* config_ = nullptr;
  double speed_;
  std::array<SimZone, kMaxChannels> zones_;
  float tankLiters_ = 800;
  float tankCapacity_ = 1000;
  bool pump_ = false;
  bool button_ = false;
  bool restartRequested_ = false;
  uint64_t startRealMs_;
  uint64_t lastStepMs_ = 0;
  std::mt19937 random_;
};

}  // namespace aquazone
