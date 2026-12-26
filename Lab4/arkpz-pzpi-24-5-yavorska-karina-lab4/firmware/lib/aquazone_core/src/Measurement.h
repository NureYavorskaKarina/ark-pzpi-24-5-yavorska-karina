// Mathematical processing of sensor data on the device.
//
// * capacitive soil moisture: two point calibration raw ADC -> %;
// * ultrasonic tank level: distance -> % of filling;
// * Hall effect flow meter: pulses -> litres and L/min;
// * median of a burst of samples and exponential smoothing (EMA);
// * water need of a zone, formula (1) of Vision & Scope.
#pragma once

#include <cstdint>
#include <vector>

namespace aquazone {

// Capacitive sensors give a LOWER raw value in WET soil.
struct MoistureCalibration {
  int dryRaw = 3000;  // ADC value in dry air or dry soil (0 %)
  int wetRaw = 1200;  // ADC value in water or saturated soil (100 %)

  bool valid() const { return dryRaw > wetRaw; }
  // theta = (dry - raw) / (dry - wet) * 100, clamped to 0..100.
  float toPercent(float raw) const;
};

struct TankGeometry {
  float emptyDistanceCm = 100;  // sensor to the bottom (empty tank)
  float fullDistanceCm = 10;    // sensor to the surface of a full tank

  bool valid() const { return emptyDistanceCm > fullDistanceCm && fullDistanceCm > 0; }
  // level = (empty - d) / (empty - full) * 100, clamped to 0..100.
  float levelPercent(float distanceCm) const;
};

// Median of a burst of samples; robust to a single wrong echo or ADC spike.
float median(std::vector<float> samples);

// Exponential moving average s_k = a * x_k + (1 - a) * s_(k-1).
class Ema {
 public:
  explicit Ema(float alpha = 0.3f) : alpha_(alpha) {}
  float add(float value);
  bool ready() const { return ready_; }
  float value() const { return value_; }
  void setAlpha(float alpha) { alpha_ = alpha; }
  void reset() { ready_ = false; }

 private:
  float alpha_;
  float value_ = 0;
  bool ready_ = false;
};

// Converts pulses of a Hall effect flow meter into volume and flow rate.
// YF-S201: f = 7.5 * Q (Hz, L/min), i.e. 450 pulses per litre.
class FlowMeter {
 public:
  explicit FlowMeter(float pulsesPerLiter = 450) : pulsesPerLiter_(pulsesPerLiter) {}
  void setPulsesPerLiter(float value) { pulsesPerLiter_ = value; }
  // Adds pulses counted since the previous call. The rate is recalculated
  // once the window (1 s) has passed, so frequent calls do not make it noisy.
  void addPulses(uint32_t pulses, uint32_t nowMs);
  float totalLiters() const { return totalPulses_ / pulsesPerLiter_; }
  // Flow over the last measured interval, L/min.
  float rateLpm() const { return rateLpm_; }
  void resetTotal() { totalPulses_ = 0; }

 private:
  float pulsesPerLiter_;
  uint64_t totalPulses_ = 0;
  uint32_t windowPulses_ = 0;
  uint32_t lastMs_ = 0;
  bool started_ = false;
  float rateLpm_ = 0;
};

// V = A * d * (target - current) * 10 litres; never negative.
float waterNeedLiters(float areaM2, float rootDepthM, float targetPercent, float currentPercent);

struct LocalPlan {
  float liters = 0;
  uint16_t minutes = 0;
};

// Limit the need by the zone volume and time limits; t = ceil(V / Q).
LocalPlan planLocalRun(float needLiters, float nominalFlowLpm, float maxLiters,
                       uint16_t maxMinutes);

}  // namespace aquazone
