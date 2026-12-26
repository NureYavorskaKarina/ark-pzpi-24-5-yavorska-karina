// Finite state machine of one watering run with autonomous safety.
//
//   Idle --start--> Checking --checks ok--> Watering --volume reached--> Finished
//                      |                       |-- stop request/button --> Stopped
//                      +--refused--> Failed    +-- low level / no flow --> Failed
//
// The pump is shared by all channels, so only one run is active at a time.
// The safety checks work without the server: the device stops by itself when
// the tank runs dry, when water does not flow or when the hard time limit ends.
#pragma once

#include <cstdint>
#include <string>

namespace aquazone {

enum class RunState { Idle, Checking, Watering, Finished, Stopped, Failed };
enum class RunSource { Server, Local };
enum class RunEventType { Started, Finished, Stopped, Failed };

const char* toString(RunState state);
const char* toString(RunEventType type);

struct RunRequest {
  std::string commandId;  // empty for a local run
  uint8_t channel = 1;
  float planLiters = 0;
  uint16_t planMinutes = 0;
  RunSource source = RunSource::Server;
};

struct RunEvent {
  RunEventType type = RunEventType::Started;
  RunRequest run;
  float usedLiters = 0;
  uint32_t durationS = 0;
  std::string note;  // reason code for stops and failures
};

struct SafetyLimits {
  float minLevelPercent = 20;    // do not start or continue below this level
  uint16_t maxMinutes = 60;      // absolute limit of any run
  uint16_t noFlowSeconds = 30;   // dry run protection delay
  float minFlowLpm = 0.5f;       // flow below this means "no water"
  float timeMarginPercent = 20;  // a run may last plan * (1 + margin)
  uint8_t channels = 4;
};

struct Measurements {
  float levelPercent = 0;
  bool levelValid = false;
  float litersDelivered = 0;  // since the start of the run
  float flowLpm = 0;
};

class WateringController {
 public:
  explicit WateringController(const SafetyLimits& limits) : limits_(limits) {}

  void setLimits(const SafetyLimits& limits) { limits_ = limits; }
  // Checks the request; on success the valve opens and a Started event is
  // produced, otherwise a Failed event with the reason.
  RunEvent start(const RunRequest& request, const Measurements& now, uint32_t nowMs);
  // Remembers a stop request; the run ends on the next update().
  void requestStop(const std::string& reason);
  // Applies the measurements; returns true and fills ``event`` when the run ends.
  bool update(const Measurements& now, uint32_t nowMs, RunEvent& event);

  bool busy() const { return state_ == RunState::Watering; }
  RunState state() const { return state_; }
  const RunRequest& current() const { return run_; }
  bool valveOpen(uint8_t channel) const { return busy() && channel == run_.channel; }
  bool pumpOn() const { return busy(); }
  // Hard limit of the current run in seconds.
  uint32_t timeLimitS() const;
  uint32_t elapsedS(uint32_t nowMs) const { return (nowMs - startedMs_) / 1000; }

 private:
  RunEvent finish(RunState state, RunEventType type, const std::string& note,
                  const Measurements& now, uint32_t nowMs);

  SafetyLimits limits_;
  RunState state_ = RunState::Idle;
  RunRequest run_;
  uint32_t startedMs_ = 0;
  std::string stopReason_;
};

}  // namespace aquazone
