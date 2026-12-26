#include "Node.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <sstream>
#include <vector>

#include "Protocol.h"

namespace aquazone {

namespace {

const size_t kBatchSize = 100;
const size_t kMaxBatchesPerReport = 3;
const size_t kOutboxLimit = 50;
const int kSamplesPerMeasurement = 5;
const uint32_t kLocalRunCooldownMs = 30UL * 60 * 1000;  // let the water soak in

std::vector<std::string> splitWords(const std::string& line) {
  std::istringstream stream(line);
  std::vector<std::string> words;
  std::string word;
  while (stream >> word) words.push_back(word);
  return words;
}

std::string format(const char* pattern, double value) {
  char buffer[48];
  std::snprintf(buffer, sizeof buffer, pattern, value);
  return buffer;
}

}  // namespace

Node::Node(Hal& hal, Transport& transport, Storage& storage, Logger& logger)
    : hal_(hal),
      transport_(transport),
      storage_(storage),
      logger_(logger),
      controller_(SafetyLimits()) {}

void Node::begin() {
  std::string stored;
  if (storage_.load(stored)) {
    int rejected = deserialize(config_, stored);
    if (rejected > 0) logger_.log("config: " + std::to_string(rejected) + " lines rejected");
  } else {
    logger_.log("config: defaults (nothing stored)");
  }
  bootId_ = hal_.random32();
  applyConfig();
  logger_.log(std::string("AquaZone node ") + kFirmwareVersion + " " + config_.serial);
}

void Node::applyConfig() {
  SafetyLimits limits;
  limits.minLevelPercent = config_.minLevelPercent;
  limits.maxMinutes = config_.maxMinutes;
  limits.noFlowSeconds = config_.noFlowSeconds;
  limits.minFlowLpm = config_.minFlowLpm;
  limits.channels = config_.channels;
  controller_.setLimits(limits);
  for (ChannelState& channel : channels_) {
    channel.moisture.setAlpha(config_.emaAlpha);
    channel.flow.setPulsesPerLiter(config_.pulsesPerLiter);
  }
  transport_.configure(config_.serverUrl, config_.deviceToken);
}

bool Node::online() const {
  if (!everOnline_) return false;
  return hal_.millis() - lastServerOkMs_ < config_.offlineMinutes * 60000UL;
}

void Node::loop() {
  uint32_t now = hal_.millis();
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
    channels_[ch - 1].flow.addPulses(hal_.takeFlowPulses(ch), now);
  }
  if (hal_.takeStopButton()) {
    controller_.requestStop("button");
    logger_.log("stop button pressed");
  }
  if (lastSampleMs_ == 0 || now - lastSampleMs_ >= config_.sampleMs) {
    lastSampleMs_ = now;
    sample(now);
    autonomy(now);
  }
  updateRun(now);
  if (now - lastReportMs_ >= config_.reportMs) {
    lastReportMs_ = now;
    report(now);
  }
  if (lastPollMs_ == 0 || now - lastPollMs_ >= config_.pollMs) {
    lastPollMs_ = now;
    poll(now);
  }
  applyOutputs();
}

// ---------------------------------------------------------------- measuring

int Node::readMoistureMedian(uint8_t channel) {
  std::vector<float> samples;
  for (int i = 0; i < kSamplesPerMeasurement; ++i) {
    samples.push_back(static_cast<float>(hal_.readMoistureRaw(channel)));
  }
  return static_cast<int>(median(samples));
}

void Node::sample(uint32_t /*now*/) {
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
    ChannelState& state = channels_[ch - 1];
    const ChannelConfig& settings = config_.channel[ch - 1];
    state.lastRaw = static_cast<float>(readMoistureMedian(ch));
    MoistureCalibration calibration{settings.dryRaw, settings.wetRaw};
    state.moisture.add(calibration.toPercent(state.lastRaw));
  }
  std::vector<float> echoes;
  for (int i = 0; i < kSamplesPerMeasurement; ++i) echoes.push_back(hal_.readTankDistanceCm());
  TankGeometry tank{config_.tankEmptyCm, config_.tankFullCm};
  float level = tank.levelPercent(median(echoes));
  levelValid_ = std::isfinite(level);
  if (levelValid_) levelPercent_ = level;
}

Measurements Node::measurements() const {
  Measurements m;
  m.levelPercent = levelPercent_;
  m.levelValid = levelValid_;
  if (controller_.busy()) {
    const ChannelState& state = channels_[controller_.current().channel - 1];
    m.litersDelivered = state.flow.totalLiters();
    m.flowLpm = state.flow.rateLpm();
  }
  return m;
}

// ---------------------------------------------------------------- telemetry

void Node::report(uint32_t /*now*/) {
  int64_t time = hal_.unixTimeMs();
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
    const ChannelState& state = channels_[ch - 1];
    if (state.moisture.ready()) {
      buffer_.push({time, state.moisture.value(), ch, SensorKind::Moisture});
    }
    buffer_.push({time, state.flow.rateLpm(), ch, SensorKind::Flow});
  }
  if (levelValid_) buffer_.push({time, levelPercent_, 0, SensorKind::Level});
  sendTelemetry();
}

void Node::sendTelemetry() {
  for (size_t batch = 0; batch < kMaxBatchesPerReport && buffer_.size() > 0; ++batch) {
    if (pendingPacketId_.empty()) {
      char id[48];
      std::snprintf(id, sizeof id, "%s-%08lx-%lu", config_.serial.c_str(),
                    static_cast<unsigned long>(bootId_),
                    static_cast<unsigned long>(++packetSequence_));
      pendingPacketId_ = id;
      pendingCount_ = std::min(kBatchSize, buffer_.size());
    }
    std::string body =
        telemetryJson(pendingPacketId_, kFirmwareVersion, buffer_.peek(pendingCount_), config_);
    HttpResponse response = transport_.send("POST", std::string(kApiPrefix) + "/telemetry", body);
    noteServer(response, hal_.millis());
    if (!response.reachedServer()) return;  // keep the same packet for the next try
    if (!response.ok()) {
      // The server rejected the data (e.g. unknown sensor code); do not block the queue.
      logger_.log("telemetry rejected " + std::to_string(response.status) + ": " + response.body);
    }
    buffer_.commit(pendingCount_);
    pendingPacketId_.clear();
    pendingCount_ = 0;
  }
}

// ---------------------------------------------------------------- commands

void Node::noteServer(const HttpResponse& response, uint32_t now) {
  if (response.reachedServer()) {
    lastServerOkMs_ = now;
    everOnline_ = true;
  }
}

void Node::enqueue(const std::string& path, const std::string& body) {
  if (outbox_.size() >= kOutboxLimit) outbox_.pop_front();
  outbox_.push_back({path, body});
}

void Node::deliverOutbox() {
  while (!outbox_.empty()) {
    const OutboxItem& item = outbox_.front();
    HttpResponse response = transport_.send("POST", item.path, item.body);
    noteServer(response, hal_.millis());
    if (!response.reachedServer()) return;  // retry with the next poll
    if (!response.ok()) {
      logger_.log("report rejected " + std::to_string(response.status) + ": " + response.body);
    }
    outbox_.pop_front();
  }
}

void Node::poll(uint32_t now) {
  deliverOutbox();
  HttpResponse response = transport_.send("GET", std::string(kApiPrefix) + "/commands", "");
  noteServer(response, now);
  if (!response.ok()) return;
  PollAnswer answer;
  std::string error;
  if (!parsePoll(response.body, answer, error)) {
    logger_.log("bad poll answer: " + error);
    return;
  }
  if (hal_.unixTimeMs() == 0 && answer.serverTimeMs > 0) hal_.setUnixTimeMs(answer.serverTimeMs);
  for (const std::string& id : answer.stop) {
    if (controller_.busy() && controller_.current().commandId == id) {
      controller_.requestStop("server");
    }
  }
  if (answer.hasStart) startRun(answer.start, now);
}

void Node::startRun(const RunRequest& request, uint32_t now) {
  ChannelState* state = nullptr;
  if (request.channel >= 1 && request.channel <= config_.channels) {
    state = &channels_[request.channel - 1];
    state->flow.resetTotal();
  }
  runStartedUnixMs_ = hal_.unixTimeMs();
  RunEvent event = controller_.start(request, measurements(), now);
  onRunEvent(event);
}

void Node::updateRun(uint32_t now) {
  RunEvent event;
  if (controller_.update(measurements(), now, event)) onRunEvent(event);
}

void Node::onRunEvent(const RunEvent& event) {
  std::string line = std::string("run ") + toString(event.type) + " ch" +
                     std::to_string(event.run.channel) + format(" %.1f L", event.usedLiters);
  if (!event.note.empty()) line += " (" + event.note + ")";
  logger_.log(line);
  if (event.run.source == RunSource::Server) {
    enqueue(std::string(kApiPrefix) + "/commands/" + event.run.commandId + "/ack", ackJson(event));
    deliverOutbox();
    return;
  }
  if (event.type == RunEventType::Started) return;
  ChannelState& state = channels_[event.run.channel - 1];
  state.hadLocalRun = true;
  state.lastLocalRunEndMs = hal_.millis();
  enqueue(std::string(kApiPrefix) + "/local-waterings",
          localRunJson(event, runStartedUnixMs_, config_));
}

// ---------------------------------------------------------------- autonomy

void Node::autonomy(uint32_t now) {
  if (!config_.autonomy || online() || controller_.busy()) return;
  if (now < config_.offlineMinutes * 60000UL) return;  // give the network a chance after boot
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
    ChannelState& state = channels_[ch - 1];
    const ChannelConfig& settings = config_.channel[ch - 1];
    if (!state.moisture.ready() || state.moisture.value() >= settings.minPercent) continue;
    if (state.hadLocalRun && now - state.lastLocalRunEndMs < kLocalRunCooldownMs) continue;
    float need = waterNeedLiters(settings.areaM2, settings.rootDepthM, settings.targetPercent,
                                 state.moisture.value());
    LocalPlan plan =
        planLocalRun(need, settings.nominalFlowLpm, settings.maxLiters, settings.maxMinutes);
    if (plan.liters <= 0) continue;
    RunRequest request;
    request.channel = ch;
    request.planLiters = plan.liters;
    request.planMinutes = plan.minutes;
    request.source = RunSource::Local;
    logger_.log("offline: local watering of ch" + std::to_string(ch));
    startRun(request, now);
    return;  // one pump, one run
  }
}

void Node::applyOutputs() {
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) hal_.setValve(ch, controller_.valveOpen(ch));
  hal_.setPump(controller_.pumpOn());
}

// ---------------------------------------------------------------- console

std::string Node::statusText() const {
  std::string text = std::string("firmware ") + kFirmwareVersion + ", " + config_.serial +
                     (online() ? ", online" : ", offline") + "\n";
  text += "tank " + (levelValid_ ? format("%.1f %%", levelPercent_) : std::string("no data")) +
          "\n";
  for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
    const ChannelState& state = channels_[ch - 1];
    text += "ch" + std::to_string(ch) + " moisture " +
            (state.moisture.ready() ? format("%.1f %%", state.moisture.value()) : "n/a") +
            format(", raw %.0f", state.lastRaw) + format(", flow %.2f L/min", state.flow.rateLpm()) +
            "\n";
  }
  text += std::string("run ") + toString(controller_.state());
  if (controller_.busy()) {
    text += " ch" + std::to_string(controller_.current().channel) +
            format(" %.1f L", measurements().litersDelivered) + " of " +
            format("%.1f L", controller_.current().planLiters);
  }
  text += "\nbuffer " + std::to_string(buffer_.size()) + "/" +
          std::to_string(buffer_.capacity()) + ", dropped " + std::to_string(buffer_.dropped()) +
          ", outbox " + std::to_string(outbox_.size());
  return text;
}

std::string Node::calibrate(const std::string& channelText, const std::string& point) {
  int ch = std::atoi(channelText.c_str());
  if (ch < 1 || ch > config_.channels || (point != "dry" && point != "wet")) {
    return "usage: calibrate <channel> dry|wet";
  }
  int raw = readMoistureMedian(static_cast<uint8_t>(ch));
  std::string key = "ch" + std::to_string(ch) + "." + point;
  SetResult result = setValue(config_, key, std::to_string(raw));
  if (result != SetResult::Ok) return std::string("error: ") + toString(result);
  channels_[ch - 1].moisture.reset();
  return key + " = " + std::to_string(raw) + " (use save to keep)";
}

std::string Node::handleCommand(const std::string& line) {
  std::vector<std::string> words = splitWords(line);
  if (words.empty()) return "";
  const std::string& command = words[0];
  if (command == "help") {
    return "status | get [key] | set <key> <value> | save | reset | calibrate <ch> dry|wet |\n"
           "run <ch> <liters> <minutes> | stop | raw | restart";
  }
  if (command == "status") return statusText();
  if (command == "get") {
    if (words.size() == 1) {
      std::string text;
      for (const std::string& key : configKeys(config_)) {
        std::string value;
        getValue(config_, key, value);
        text += key + "=" + value + "\n";
      }
      return text;
    }
    std::string value;
    return getValue(config_, words[1], value) ? words[1] + "=" + value : "error: unknown key";
  }
  if (command == "set" && words.size() >= 3) {
    std::string value = line.substr(line.find(words[1]) + words[1].size() + 1);
    SetResult result = setValue(config_, words[1], value);
    if (result != SetResult::Ok) return std::string("error: ") + toString(result);
    applyConfig();
    return "ok (use save to keep after restart)";
  }
  if (command == "save") {
    std::vector<std::string> problems = validate(config_);
    if (!problems.empty()) return "error: " + problems.front();
    return storage_.save(serialize(config_)) ? "saved" : "error: storage";
  }
  if (command == "reset") {
    config_ = Config();
    applyConfig();
    return "defaults restored (use save to keep)";
  }
  if (command == "calibrate" && words.size() == 3) return calibrate(words[1], words[2]);
  if (command == "run" && words.size() == 4) {
    // Technician's local valve test: same safety checks as any other run.
    RunRequest request;
    request.channel = static_cast<uint8_t>(std::atoi(words[1].c_str()));
    request.planLiters = static_cast<float>(std::atof(words[2].c_str()));
    request.planMinutes = static_cast<uint16_t>(std::atoi(words[3].c_str()));
    request.source = RunSource::Local;
    startRun(request, hal_.millis());
    return std::string("run ") + toString(controller_.state());
  }
  if (command == "stop") {
    controller_.requestStop("console");
    return "stop requested";
  }
  if (command == "raw") {
    std::string text;
    for (uint8_t ch = 1; ch <= config_.channels; ++ch) {
      text += "ch" + std::to_string(ch) + " raw " + std::to_string(hal_.readMoistureRaw(ch)) + "\n";
    }
    return text + format("tank distance %.1f cm", hal_.readTankDistanceCm());
  }
  if (command == "restart") {
    hal_.restart();
    return "restarting";
  }
  return "unknown command, try help";
}

}  // namespace aquazone
