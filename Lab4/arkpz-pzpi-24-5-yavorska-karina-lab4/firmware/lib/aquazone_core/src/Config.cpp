#include "Config.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <sstream>

namespace aquazone {

namespace {

// Integer kinds name the C++ type of the target, so writes use the right width.
enum class Kind { Text, Secret, Bool, Float, U8, U16, U32, I32 };

bool isInteger(Kind kind) {
  return kind == Kind::U8 || kind == Kind::U16 || kind == Kind::U32 || kind == Kind::I32;
}

struct Field {
  std::string key;
  Kind kind;
  void* target;
  double min;
  double max;
};

// Table of all settings of a given config instance.
std::vector<Field> fields(Config& c) {
  std::vector<Field> list = {
      {"wifi.ssid", Kind::Text, &c.wifiSsid, 0, 32},
      {"wifi.pass", Kind::Secret, &c.wifiPassword, 0, 64},
      {"server.url", Kind::Text, &c.serverUrl, 8, 120},
      {"device.token", Kind::Secret, &c.deviceToken, 0, 128},
      {"device.serial", Kind::Text, &c.serial, 4, 40},
      {"channels", Kind::U8, &c.channels, 1, kMaxChannels},
      {"tank.code", Kind::Text, &c.tankCode, 1, 32},
      {"tank.empty_cm", Kind::Float, &c.tankEmptyCm, 5, 500},
      {"tank.full_cm", Kind::Float, &c.tankFullCm, 2, 400},
      {"flow.k", Kind::Float, &c.pulsesPerLiter, 1, 10000},
      {"safety.min_level", Kind::Float, &c.minLevelPercent, 0, 100},
      {"safety.max_minutes", Kind::U16, &c.maxMinutes, 1, 240},
      {"safety.no_flow_s", Kind::U16, &c.noFlowSeconds, 5, 600},
      {"safety.min_flow", Kind::Float, &c.minFlowLpm, 0, 100},
      {"ema.alpha", Kind::Float, &c.emaAlpha, 0.05, 1},
      {"sample.ms", Kind::U32, &c.sampleMs, 500, 600000},
      {"report.ms", Kind::U32, &c.reportMs, 5000, 3600000},
      {"poll.ms", Kind::U32, &c.pollMs, 1000, 600000},
      {"auto.enabled", Kind::Bool, &c.autonomy, 0, 1},
      {"auto.offline_min", Kind::U16, &c.offlineMinutes, 1, 1440},
  };
  for (uint8_t i = 0; i < kMaxChannels; ++i) {
    ChannelConfig& ch = c.channel[i];
    std::string p = "ch" + std::to_string(i + 1) + ".";
    list.push_back({p + "moisture", Kind::Text, &ch.moistureCode, 1, 32});
    list.push_back({p + "flow", Kind::Text, &ch.flowCode, 1, 32});
    list.push_back({p + "dry", Kind::I32, &ch.dryRaw, 0, 4095});
    list.push_back({p + "wet", Kind::I32, &ch.wetRaw, 0, 4095});
    list.push_back({p + "min", Kind::Float, &ch.minPercent, 0, 100});
    list.push_back({p + "target", Kind::Float, &ch.targetPercent, 0, 100});
    list.push_back({p + "area", Kind::Float, &ch.areaM2, 0.1, 100000});
    list.push_back({p + "depth", Kind::Float, &ch.rootDepthM, 0.01, 3});
    list.push_back({p + "max_liters", Kind::Float, &ch.maxLiters, 0.1, 100000});
    list.push_back({p + "flow_lpm", Kind::Float, &ch.nominalFlowLpm, 0.01, 10000});
    list.push_back({p + "max_minutes", Kind::U16, &ch.maxMinutes, 1, 240});
  }
  return list;
}

void storeInt(Kind kind, void* target, long value) {
  switch (kind) {
    case Kind::U8: *static_cast<uint8_t*>(target) = static_cast<uint8_t>(value); break;
    case Kind::U16: *static_cast<uint16_t*>(target) = static_cast<uint16_t>(value); break;
    case Kind::U32: *static_cast<uint32_t*>(target) = static_cast<uint32_t>(value); break;
    default: *static_cast<int*>(target) = static_cast<int>(value);
  }
}

long loadInt(Kind kind, const void* target) {
  switch (kind) {
    case Kind::U8: return *static_cast<const uint8_t*>(target);
    case Kind::U16: return *static_cast<const uint16_t*>(target);
    case Kind::U32: return static_cast<long>(*static_cast<const uint32_t*>(target));
    default: return *static_cast<const int*>(target);
  }
}

bool parseNumber(const std::string& text, double& number) {
  if (text.empty()) return false;
  char* end = nullptr;
  number = std::strtod(text.c_str(), &end);
  return end && *end == '\0' && std::isfinite(number);
}

std::string formatFloat(float value) {
  char buffer[24];
  std::snprintf(buffer, sizeof buffer, "%g", value);
  return buffer;
}

}  // namespace

Config::Config() {
  for (uint8_t i = 0; i < kMaxChannels; ++i) {
    channel[i].moistureCode = "M-" + std::to_string(i + 1);
    channel[i].flowCode = "F-" + std::to_string(i + 1);
  }
}

const char* toString(SetResult result) {
  switch (result) {
    case SetResult::Ok: return "ok";
    case SetResult::UnknownKey: return "unknown key";
    case SetResult::BadValue: return "bad value";
    case SetResult::OutOfRange: return "out of range";
  }
  return "?";
}

SetResult setValue(Config& config, const std::string& key, const std::string& value) {
  for (const Field& field : fields(config)) {
    if (field.key != key) continue;
    switch (field.kind) {
      case Kind::Text:
      case Kind::Secret:
        if (value.size() < field.min || value.size() > field.max) return SetResult::OutOfRange;
        *static_cast<std::string*>(field.target) = value;
        return SetResult::Ok;
      case Kind::Bool:
        if (value == "1" || value == "true" || value == "on") {
          *static_cast<bool*>(field.target) = true;
        } else if (value == "0" || value == "false" || value == "off") {
          *static_cast<bool*>(field.target) = false;
        } else {
          return SetResult::BadValue;
        }
        return SetResult::Ok;
      default: {
        double number;
        if (!parseNumber(value, number)) return SetResult::BadValue;
        bool integer = isInteger(field.kind);
        if (integer && number != std::floor(number)) return SetResult::BadValue;
        if (number < field.min || number > field.max) return SetResult::OutOfRange;
        if (integer) {
          storeInt(field.kind, field.target, static_cast<long>(number));
        } else {
          *static_cast<float*>(field.target) = static_cast<float>(number);
        }
        return SetResult::Ok;
      }
    }
  }
  return SetResult::UnknownKey;
}

bool getValue(const Config& config, const std::string& key, std::string& value,
              bool maskSecrets) {
  Config& mutableConfig = const_cast<Config&>(config);  // the table only reads here
  for (const Field& field : fields(mutableConfig)) {
    if (field.key != key) continue;
    switch (field.kind) {
      case Kind::Text: value = *static_cast<const std::string*>(field.target); break;
      case Kind::Secret: {
        const std::string& secret = *static_cast<const std::string*>(field.target);
        value = maskSecrets ? (secret.empty() ? "" : "******") : secret;
        break;
      }
      case Kind::Bool: value = *static_cast<const bool*>(field.target) ? "1" : "0"; break;
      case Kind::Float: value = formatFloat(*static_cast<const float*>(field.target)); break;
      default: value = std::to_string(loadInt(field.kind, field.target));
    }
    return true;
  }
  return false;
}

std::vector<std::string> configKeys(const Config& config) {
  std::vector<std::string> keys;
  for (const Field& field : fields(const_cast<Config&>(config))) keys.push_back(field.key);
  return keys;
}

std::vector<std::string> validate(const Config& config) {
  std::vector<std::string> problems;
  if (config.tankFullCm >= config.tankEmptyCm) {
    problems.push_back("tank.full_cm must be less than tank.empty_cm");
  }
  for (uint8_t i = 0; i < config.channels; ++i) {
    const ChannelConfig& ch = config.channel[i];
    std::string p = "ch" + std::to_string(i + 1);
    if (ch.wetRaw >= ch.dryRaw) problems.push_back(p + ".wet must be less than " + p + ".dry");
    if (ch.minPercent >= ch.targetPercent) {
      problems.push_back(p + ".min must be less than " + p + ".target");
    }
  }
  if (config.serverUrl.rfind("http://", 0) != 0 && config.serverUrl.rfind("https://", 0) != 0) {
    problems.push_back("server.url must start with http:// or https://");
  }
  return problems;
}

std::string serialize(const Config& config) {
  std::string text;
  for (const std::string& key : configKeys(config)) {
    std::string value;
    getValue(config, key, value, false);
    text += key + "=" + value + "\n";
  }
  return text;
}

int deserialize(Config& config, const std::string& text) {
  int rejected = 0;
  std::istringstream lines(text);
  std::string line;
  while (std::getline(lines, line)) {
    if (line.empty() || line[0] == '#') continue;
    size_t eq = line.find('=');
    if (eq == std::string::npos ||
        setValue(config, line.substr(0, eq), line.substr(eq + 1)) != SetResult::Ok) {
      ++rejected;
    }
  }
  return rejected;
}

}  // namespace aquazone
