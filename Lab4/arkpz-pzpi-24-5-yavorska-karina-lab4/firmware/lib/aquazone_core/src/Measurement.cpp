#include "Measurement.h"

#include <algorithm>
#include <cmath>

namespace aquazone {

namespace {
float clampPercent(float value) { return std::min(100.0f, std::max(0.0f, value)); }
}  // namespace

float MoistureCalibration::toPercent(float raw) const {
  if (!valid()) return NAN;
  return clampPercent((dryRaw - raw) / static_cast<float>(dryRaw - wetRaw) * 100.0f);
}

float TankGeometry::levelPercent(float distanceCm) const {
  if (!valid() || !std::isfinite(distanceCm) || distanceCm <= 0) return NAN;
  return clampPercent((emptyDistanceCm - distanceCm) / (emptyDistanceCm - fullDistanceCm) * 100);
}

float median(std::vector<float> samples) {
  samples.erase(std::remove_if(samples.begin(), samples.end(),
                               [](float v) { return !std::isfinite(v); }),
                samples.end());
  if (samples.empty()) return NAN;
  std::sort(samples.begin(), samples.end());
  size_t middle = samples.size() / 2;
  if (samples.size() % 2 == 1) return samples[middle];
  return (samples[middle - 1] + samples[middle]) / 2;
}

float Ema::add(float value) {
  if (!std::isfinite(value)) return value_;
  value_ = ready_ ? alpha_ * value + (1 - alpha_) * value_ : value;
  ready_ = true;
  return value_;
}

const uint32_t kFlowWindowMs = 1000;

void FlowMeter::addPulses(uint32_t pulses, uint32_t nowMs) {
  totalPulses_ += pulses;
  windowPulses_ += pulses;
  if (!started_) {
    started_ = true;
    lastMs_ = nowMs;
    windowPulses_ = 0;
    return;
  }
  uint32_t elapsed = nowMs - lastMs_;  // unsigned arithmetic survives millis() overflow
  if (elapsed >= kFlowWindowMs) {
    rateLpm_ = windowPulses_ / pulsesPerLiter_ / (elapsed / 60000.0f);
    windowPulses_ = 0;
    lastMs_ = nowMs;
  }
}

float waterNeedLiters(float areaM2, float rootDepthM, float targetPercent, float currentPercent) {
  if (areaM2 <= 0 || rootDepthM <= 0 || !std::isfinite(currentPercent)) return 0;
  return areaM2 * rootDepthM * std::max(0.0f, targetPercent - currentPercent) * 10.0f;
}

LocalPlan planLocalRun(float needLiters, float nominalFlowLpm, float maxLiters,
                       uint16_t maxMinutes) {
  LocalPlan plan;
  if (needLiters <= 0 || nominalFlowLpm <= 0) return plan;
  plan.liters = std::min(needLiters, maxLiters);
  float minutes = std::ceil(plan.liters / nominalFlowLpm);
  if (minutes > maxMinutes) {
    minutes = maxMinutes;
    plan.liters = nominalFlowLpm * maxMinutes;
  }
  plan.minutes = static_cast<uint16_t>(minutes);
  return plan;
}

}  // namespace aquazone
