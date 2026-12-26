#include "WateringController.h"

#include <algorithm>
#include <cmath>

namespace aquazone {

const char* toString(RunState state) {
  switch (state) {
    case RunState::Idle: return "idle";
    case RunState::Checking: return "checking";
    case RunState::Watering: return "watering";
    case RunState::Finished: return "finished";
    case RunState::Stopped: return "stopped";
    case RunState::Failed: return "failed";
  }
  return "?";
}

const char* toString(RunEventType type) {
  switch (type) {
    case RunEventType::Started: return "started";
    case RunEventType::Finished: return "finished";
    case RunEventType::Stopped: return "stopped";
    case RunEventType::Failed: return "failed";
  }
  return "?";
}

uint32_t WateringController::timeLimitS() const {
  float planned = run_.planMinutes * 60.0f * (1 + limits_.timeMarginPercent / 100);
  return static_cast<uint32_t>(std::min(planned, limits_.maxMinutes * 60.0f));
}

RunEvent WateringController::start(const RunRequest& request, const Measurements& now,
                                   uint32_t nowMs) {
  RunEvent event;
  event.run = request;
  event.type = RunEventType::Failed;
  if (busy()) {
    event.note = "busy";
    return event;
  }
  run_ = request;
  state_ = RunState::Checking;
  if (request.channel < 1 || request.channel > limits_.channels) {
    event.note = "bad_channel";
  } else if (request.planLiters <= 0 || request.planMinutes == 0) {
    event.note = "empty_plan";
  } else if (!now.levelValid) {
    event.note = "no_level";  // never run the pump blind
  } else if (now.levelPercent < limits_.minLevelPercent) {
    event.note = "low_level";
  }
  if (!event.note.empty()) {
    state_ = RunState::Failed;
    return event;
  }
  state_ = RunState::Watering;
  startedMs_ = nowMs;
  stopReason_.clear();
  event.type = RunEventType::Started;
  return event;
}

void WateringController::requestStop(const std::string& reason) {
  if (busy() && stopReason_.empty()) stopReason_ = reason;
}

bool WateringController::update(const Measurements& now, uint32_t nowMs, RunEvent& event) {
  if (!busy()) return false;
  uint32_t elapsed = elapsedS(nowMs);
  if (!stopReason_.empty()) {
    event = finish(RunState::Stopped, RunEventType::Stopped, stopReason_, now, nowMs);
  } else if (!now.levelValid || now.levelPercent < limits_.minLevelPercent) {
    event = finish(RunState::Failed, RunEventType::Failed,
                   now.levelValid ? "low_level" : "no_level", now, nowMs);
  } else if (now.litersDelivered >= run_.planLiters) {
    event = finish(RunState::Finished, RunEventType::Finished, "", now, nowMs);
  } else if (elapsed >= timeLimitS()) {
    event = finish(RunState::Finished, RunEventType::Finished, "time_limit", now, nowMs);
  } else if (elapsed >= limits_.noFlowSeconds && now.flowLpm < limits_.minFlowLpm) {
    event = finish(RunState::Failed, RunEventType::Failed, "no_flow", now, nowMs);
  } else {
    return false;
  }
  return true;
}

RunEvent WateringController::finish(RunState state, RunEventType type, const std::string& note,
                                    const Measurements& now, uint32_t nowMs) {
  RunEvent event;
  event.type = type;
  event.run = run_;
  event.usedLiters = std::round(now.litersDelivered * 10) / 10;
  event.durationS = elapsedS(nowMs);
  event.note = note;
  state_ = state;
  return event;
}

}  // namespace aquazone
