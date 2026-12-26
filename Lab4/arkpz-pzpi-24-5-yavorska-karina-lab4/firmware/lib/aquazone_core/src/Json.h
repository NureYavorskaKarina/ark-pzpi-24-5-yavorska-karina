// Minimal JSON writer and parser for the device protocol.
//
// The protocol uses small documents (telemetry packets, poll answers, acks),
// so a compact own implementation avoids an external dependency and works
// the same on ESP32 and on the host.
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace aquazone {

// Appends JSON tokens to a string; the caller keeps the structure valid.
class JsonWriter {
 public:
  JsonWriter& beginObject();
  JsonWriter& endObject();
  JsonWriter& beginArray();
  JsonWriter& endArray();
  JsonWriter& key(const std::string& name);
  JsonWriter& value(const std::string& text);
  JsonWriter& value(const char* text);
  JsonWriter& value(double number, int decimals = 3);
  JsonWriter& value(int64_t number);
  JsonWriter& value(bool flag);
  JsonWriter& null();
  const std::string& str() const { return out_; }

 private:
  void separator();
  std::string out_;
  bool needComma_ = false;
};

std::string escapeJson(const std::string& text);

enum class JsonType { Null, Bool, Number, String, Array, Object };

class JsonValue {
 public:
  JsonType type = JsonType::Null;
  bool boolean = false;
  double number = 0;
  std::string text;
  std::vector<JsonValue> items;                            // Array
  std::vector<std::pair<std::string, JsonValue>> members;  // Object

  bool isNull() const { return type == JsonType::Null; }
  // Member of an object or a shared Null value when absent.
  const JsonValue& operator[](const std::string& name) const;
  double asNumber(double fallback = 0) const;
  std::string asString(const std::string& fallback = "") const;
};

// Parses ``input``; returns false and fills ``error`` on malformed input.
bool parseJson(const std::string& input, JsonValue& result, std::string& error);

}  // namespace aquazone
