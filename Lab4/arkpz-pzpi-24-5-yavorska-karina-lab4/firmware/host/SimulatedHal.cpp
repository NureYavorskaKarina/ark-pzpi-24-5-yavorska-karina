#include "SimulatedHal.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <sstream>

namespace aquazone {

namespace {

uint64_t realMs() {
  using namespace std::chrono;
  return static_cast<uint64_t>(
      duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count());
}

}  // namespace

SimulatedHal::SimulatedHal(double speed)
    : speed_(speed), startRealMs_(realMs()), random_(std::random_device{}()) {
  const float start[kMaxChannels] = {45, 38, 33, 50};
  for (uint8_t i = 0; i < kMaxChannels; ++i) zones_[i].moisture = start[i];
  // The first sensor differs from the default calibration, so "calibrate" has a visible effect.
  zones_[0].sensorDryRaw = 3150;
  zones_[0].sensorWetRaw = 1350;
}

uint32_t SimulatedHal::millis() {
  return static_cast<uint32_t>((realMs() - startRealMs_) * speed_);
}

int64_t SimulatedHal::unixTimeMs() {
  using namespace std::chrono;
  return duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
}

void SimulatedHal::step() {
  if (config_ == nullptr) return;
  uint64_t now = millis();
  double dtMin = (now - lastStepMs_) / 60000.0;
  lastStepMs_ = now;
  for (uint8_t i = 0; i < config_->channels; ++i) {
    SimZone& zone = zones_[i];
    const ChannelConfig& settings = config_->channel[i];
    double flow = zone.leakLpm;
    if (zone.valve && pump_ && tankLiters_ > 0) flow += settings.nominalFlowLpm * zone.clogFactor;
    double liters = std::min<double>(flow * dtMin, tankLiters_);
    tankLiters_ -= static_cast<float>(liters);
    double gain = liters / (settings.areaM2 * settings.rootDepthM * 10);
    zone.moisture += static_cast<float>(gain - zone.dryingPerHour * dtMin / 60);
    zone.moisture = std::min(100.0f, std::max(0.0f, zone.moisture));
    zone.pulseRemainder += liters * config_->pulsesPerLiter;
    uint32_t whole = static_cast<uint32_t>(zone.pulseRemainder);
    zone.pulses += whole;
    zone.pulseRemainder -= whole;
  }
}

int SimulatedHal::readMoistureRaw(uint8_t channel) {
  const SimZone& zone = zones_[channel - 1];
  std::normal_distribution<float> noise(0, zone.stuck ? 0 : 6);
  float raw = zone.sensorDryRaw - zone.moisture / 100 * (zone.sensorDryRaw - zone.sensorWetRaw);
  if (zone.stuck) raw = 2222;
  return static_cast<int>(std::lround(raw + noise(random_)));
}

float SimulatedHal::readTankDistanceCm() {
  float level = tankLiters_ / tankCapacity_;
  std::normal_distribution<float> noise(0, 0.3f);
  return config_->tankEmptyCm - level * (config_->tankEmptyCm - config_->tankFullCm) + noise(random_);
}

uint32_t SimulatedHal::takeFlowPulses(uint8_t channel) {
  step();
  SimZone& zone = zones_[channel - 1];
  uint32_t pulses = zone.pulses;
  zone.pulses = 0;
  return pulses;
}

void SimulatedHal::setValve(uint8_t channel, bool open) { zones_[channel - 1].valve = open; }

bool SimulatedHal::takeStopButton() {
  bool pressed = button_;
  button_ = false;
  return pressed;
}

void SimulatedHal::restart() { restartRequested_ = true; }

std::string SimulatedHal::command(const std::string& line) {
  std::istringstream in(line);
  std::string sim, what;
  int channel = 0;
  float value = 0;
  in >> sim >> what;
  if (what == "button") {
    button_ = true;
    return "button pressed";
  }
  if (what == "tank" && in >> value) {
    tankLiters_ = tankCapacity_ * std::min(100.0f, std::max(0.0f, value)) / 100;
    return "tank set";
  }
  if (what == "state") {
    std::ostringstream out;
    out << "tank " << tankLiters_ << " L of " << tankCapacity_ << "\n";
    for (uint8_t i = 0; i < config_->channels; ++i) {
      const SimZone& zone = zones_[i];
      out << "zone" << i + 1 << " moisture " << zone.moisture << " %, valve "
          << (zone.valve ? "open" : "closed") << ", leak " << zone.leakLpm << ", clog "
          << zone.clogFactor << (zone.stuck ? ", stuck" : "") << "\n";
    }
    return out.str();
  }
  if (!(in >> channel) || channel < 1 || channel > config_->channels) {
    return "sim button | sim tank <%> | sim state | sim moisture|leak|clog|dry <ch> <value> | "
           "sim stuck <ch> 0|1";
  }
  SimZone& zone = zones_[channel - 1];
  in >> value;
  if (what == "moisture") zone.moisture = value;
  else if (what == "leak") zone.leakLpm = value;
  else if (what == "clog") zone.clogFactor = value;
  else if (what == "dry") zone.dryingPerHour = value;
  else if (what == "stuck") zone.stuck = value != 0;
  else return "unknown sim command";
  return "zone " + std::to_string(channel) + " " + what + " set";
}

}  // namespace aquazone
