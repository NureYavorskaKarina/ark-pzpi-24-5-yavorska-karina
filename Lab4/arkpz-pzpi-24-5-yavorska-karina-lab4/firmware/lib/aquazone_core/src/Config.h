// Settings of the IoT node: network, server, channels, calibration, safety.
//
// Every setting has a text key such as ``ch1.dry`` or ``safety.min_level``.
// The same keys are used by the serial console, by the BLE characteristic of
// the mobile app and by the persistent storage (key=value lines), so there is
// one place that validates every value.
#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace aquazone {

const uint8_t kMaxChannels = 4;

struct ChannelConfig {
  std::string moistureCode;   // sensor code registered on the server, e.g. M-1
  std::string flowCode;       // e.g. F-1
  int dryRaw = 3000;          // calibration of the moisture sensor
  int wetRaw = 1200;
  float minPercent = 30;      // local autonomy: start below this moisture
  float targetPercent = 55;   // and water up to this moisture
  float areaM2 = 10;
  float rootDepthM = 0.3f;
  float maxLiters = 100;
  float nominalFlowLpm = 10;
  uint16_t maxMinutes = 20;
};

struct Config {
  std::string wifiSsid;
  std::string wifiPassword;
  std::string serverUrl = "http://192.168.1.10:8000";
  std::string deviceToken;
  std::string serial = "ESP32-0001";
  uint8_t channels = 4;
  std::array<ChannelConfig, kMaxChannels> channel;
  std::string tankCode = "TANK-1";
  float tankEmptyCm = 100;
  float tankFullCm = 10;
  float pulsesPerLiter = 450;
  float minLevelPercent = 20;
  uint16_t maxMinutes = 60;
  uint16_t noFlowSeconds = 30;
  float minFlowLpm = 0.5f;
  float emaAlpha = 0.3f;
  uint32_t sampleMs = 5000;
  uint32_t reportMs = 60000;
  uint32_t pollMs = 10000;
  bool autonomy = true;        // local watering when the server is unreachable
  uint16_t offlineMinutes = 15;

  Config();
};

enum class SetResult { Ok, UnknownKey, BadValue, OutOfRange };

const char* toString(SetResult result);

// Sets one value from text; the value is checked against its type and range.
SetResult setValue(Config& config, const std::string& key, const std::string& value);
// Returns false if the key is unknown.
bool getValue(const Config& config, const std::string& key, std::string& value,
              bool maskSecrets = true);
std::vector<std::string> configKeys(const Config& config);
// Cross field checks (calibration order, tank geometry, moisture range).
std::vector<std::string> validate(const Config& config);

// key=value lines; secrets are included because this is the storage format.
std::string serialize(const Config& config);
// Applies key=value lines; returns the number of rejected lines.
int deserialize(Config& config, const std::string& text);

}  // namespace aquazone
