// Messages exchanged with the REST API of the server (JSON over HTTP(S)).
//
//   POST /api/v1/device/telemetry            batch of readings with packetId
//   GET  /api/v1/device/commands             command to start, commands to stop
//   POST /api/v1/device/commands/{id}/ack    started / finished / stopped / failed
//   POST /api/v1/device/local-waterings      run started by the device itself
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "Config.h"
#include "TelemetryBuffer.h"
#include "WateringController.h"

namespace aquazone {

const char* const kApiPrefix = "/api/v1/device";

std::string isoTime(int64_t unixMs);
// Readings with sensor codes from the configuration; time is omitted if unknown.
std::string telemetryJson(const std::string& packetId, const std::string& firmware,
                          const std::vector<Reading>& readings, const Config& config);
std::string ackJson(const RunEvent& event);
std::string localRunJson(const RunEvent& event, int64_t startedUnixMs, const Config& config);

struct PollAnswer {
  bool hasStart = false;
  RunRequest start;
  std::vector<std::string> stop;
  int64_t serverTimeMs = 0;
};

bool parsePoll(const std::string& body, PollAnswer& answer, std::string& error);
// Parses an ISO 8601 UTC time such as 2026-12-08T10:00:00.123Z; 0 on failure.
int64_t parseIsoTime(const std::string& text);

}  // namespace aquazone
