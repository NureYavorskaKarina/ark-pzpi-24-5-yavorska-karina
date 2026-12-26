#include "Protocol.h"

#include <cmath>
#include <cstdio>
#include <ctime>

#include "Json.h"

namespace aquazone {

namespace {

// Days since 1970-01-01 for a civil date (algorithm by H. Hinnant).
int64_t daysFromCivil(int64_t y, unsigned m, unsigned d) {
  y -= m <= 2;
  const int64_t era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = static_cast<unsigned>(y - era * 400);
  const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097 + static_cast<int64_t>(doe) - 719468;
}

std::string sensorCode(const Reading& reading, const Config& config) {
  if (reading.kind == SensorKind::Level) return config.tankCode;
  const ChannelConfig& ch = config.channel[reading.channel - 1];
  return reading.kind == SensorKind::Moisture ? ch.moistureCode : ch.flowCode;
}

}  // namespace

std::string isoTime(int64_t unixMs) {
  time_t seconds = static_cast<time_t>(unixMs / 1000);
  struct tm utc;
  gmtime_r(&seconds, &utc);
  char buffer[48];
  std::snprintf(buffer, sizeof buffer, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour, utc.tm_min,
                utc.tm_sec, static_cast<int>(unixMs % 1000));
  return buffer;
}

int64_t parseIsoTime(const std::string& text) {
  int year, month, day, hour, minute;
  double second;
  if (std::sscanf(text.c_str(), "%d-%d-%dT%d:%d:%lf", &year, &month, &day, &hour, &minute,
                  &second) != 6) {
    return 0;
  }
  int64_t days = daysFromCivil(year, month, day);
  double total = ((days * 24.0 + hour) * 60 + minute) * 60 + second;
  return static_cast<int64_t>(std::llround(total * 1000));
}

std::string telemetryJson(const std::string& packetId, const std::string& firmware,
                          const std::vector<Reading>& readings, const Config& config) {
  JsonWriter json;
  json.beginObject().key("packetId").value(packetId).key("firmware").value(firmware);
  json.key("readings").beginArray();
  for (const Reading& reading : readings) {
    json.beginObject()
        .key("code").value(sensorCode(reading, config))
        .key("type").value(toString(reading.kind))
        .key("value").value(static_cast<double>(reading.value), 2);
    if (reading.timeMs > 0) json.key("time").value(isoTime(reading.timeMs));
    json.endObject();
  }
  json.endArray().endObject();
  return json.str();
}

std::string ackJson(const RunEvent& event) {
  JsonWriter json;
  json.beginObject().key("event").value(toString(event.type));
  if (event.type != RunEventType::Started) {
    json.key("usedLiters").value(static_cast<double>(event.usedLiters), 1);
  }
  if (!event.note.empty()) json.key("note").value(event.note);
  json.endObject();
  return json.str();
}

std::string localRunJson(const RunEvent& event, int64_t startedUnixMs, const Config& config) {
  JsonWriter json;
  json.beginObject()
      .key("moistureCode").value(config.channel[event.run.channel - 1].moistureCode)
      .key("planLiters").value(static_cast<double>(event.run.planLiters), 1)
      .key("planMinutes").value(static_cast<int64_t>(event.run.planMinutes))
      .key("usedLiters").value(static_cast<double>(event.usedLiters), 1)
      .key("durationS").value(static_cast<int64_t>(event.durationS))
      .key("result").value(toString(event.type));
  if (startedUnixMs > 0) json.key("startedAt").value(isoTime(startedUnixMs));
  if (!event.note.empty()) json.key("note").value(event.note);
  json.endObject();
  return json.str();
}

bool parsePoll(const std::string& body, PollAnswer& answer, std::string& error) {
  JsonValue root;
  if (!parseJson(body, root, error)) return false;
  if (root.type != JsonType::Object) {
    error = "object expected";
    return false;
  }
  answer = PollAnswer();
  const JsonValue& start = root["start"];
  if (start.type == JsonType::Object) {
    answer.hasStart = true;
    answer.start.commandId = start["commandId"].asString();
    answer.start.channel = static_cast<uint8_t>(start["valveChannel"].asNumber(0));
    answer.start.planLiters = static_cast<float>(start["planLiters"].asNumber(0));
    answer.start.planMinutes = static_cast<uint16_t>(start["planMinutes"].asNumber(0));
    answer.start.source = RunSource::Server;
    if (answer.start.commandId.empty()) {
      error = "start without commandId";
      return false;
    }
  }
  for (const JsonValue& id : root["stop"].items) answer.stop.push_back(id.asString());
  answer.serverTimeMs = parseIsoTime(root["serverTime"].asString());
  return true;
}

}  // namespace aquazone
