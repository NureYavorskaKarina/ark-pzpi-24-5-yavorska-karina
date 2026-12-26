// Unit tests of the device logic, run on the host: make test

#include <map>

#include "Config.h"
#include "Json.h"
#include "Measurement.h"
#include "Node.h"
#include "Protocol.h"
#include "TelemetryBuffer.h"
#include "WateringController.h"
#include "minitest.h"

using namespace aquazone;

// ---------------------------------------------------------------- measurement

TEST(moisture_calibration_is_linear_and_clamped) {
  MoistureCalibration calibration{3000, 1200};
  CHECK_NEAR(calibration.toPercent(3000), 0, 1e-4);
  CHECK_NEAR(calibration.toPercent(1200), 100, 1e-4);
  CHECK_NEAR(calibration.toPercent(2100), 50, 1e-4);
  CHECK_NEAR(calibration.toPercent(3500), 0, 1e-4);
  CHECK(std::isnan(MoistureCalibration{1000, 2000}.toPercent(1500)));
}

TEST(tank_level_from_distance) {
  TankGeometry tank{100, 10};
  CHECK_NEAR(tank.levelPercent(100), 0, 1e-4);
  CHECK_NEAR(tank.levelPercent(10), 100, 1e-4);
  CHECK_NEAR(tank.levelPercent(55), 50, 1e-4);
  CHECK(std::isnan(tank.levelPercent(NAN)));
}

TEST(median_ignores_spike_and_nan) {
  CHECK_NEAR(median({40, 41, 900, 42, 40.5f}), 41, 1e-4);
  CHECK_NEAR(median({1, NAN, 3}), 2, 1e-4);
  CHECK(std::isnan(median({NAN})));
}

TEST(ema_follows_formula) {
  Ema ema(0.5f);
  CHECK_NEAR(ema.add(10), 10, 1e-4);
  CHECK_NEAR(ema.add(20), 15, 1e-4);
  CHECK_NEAR(ema.add(20), 17.5, 1e-4);
}

TEST(flow_meter_volume_and_rate) {
  FlowMeter meter(450);
  meter.addPulses(0, 0);
  meter.addPulses(450, 1000);  // 1 L in 1 s = 60 L/min
  CHECK_NEAR(meter.totalLiters(), 1, 1e-4);
  CHECK_NEAR(meter.rateLpm(), 60, 1e-3);
  meter.addPulses(75, 1500);  // window not over yet: rate unchanged
  CHECK_NEAR(meter.rateLpm(), 60, 1e-3);
  meter.addPulses(0, 2000);  // 75 pulses in 1 s = 10 L/min
  CHECK_NEAR(meter.rateLpm(), 10, 1e-3);
}

TEST(water_need_and_local_plan) {
  CHECK_NEAR(waterNeedLiters(10, 0.3f, 55, 40), 450, 1e-3);
  CHECK_NEAR(waterNeedLiters(10, 0.3f, 55, 60), 0, 1e-6);
  LocalPlan plan = planLocalRun(450, 10, 100, 20);
  CHECK_NEAR(plan.liters, 100, 1e-4);
  CHECK(plan.minutes == 10);
  LocalPlan byTime = planLocalRun(450, 10, 400, 20);
  CHECK_NEAR(byTime.liters, 200, 1e-4);
  CHECK(byTime.minutes == 20);
}

// ---------------------------------------------------------------- state machine

Measurements level(float percent, float liters = 0, float flow = 10) {
  Measurements m;
  m.levelPercent = percent;
  m.levelValid = true;
  m.litersDelivered = liters;
  m.flowLpm = flow;
  return m;
}

RunRequest request(float liters = 50, uint16_t minutes = 5) {
  RunRequest r;
  r.commandId = "c1";
  r.channel = 1;
  r.planLiters = liters;
  r.planMinutes = minutes;
  return r;
}

TEST(controller_refuses_low_or_unknown_level) {
  WateringController controller{SafetyLimits()};
  RunEvent event = controller.start(request(), level(10), 0);
  CHECK(event.type == RunEventType::Failed && event.note == "low_level");
  Measurements unknown;
  event = controller.start(request(), unknown, 0);
  CHECK(event.note == "no_level");
  event = controller.start(request(50, 0), level(80), 0);
  CHECK(event.note == "empty_plan");
  RunRequest wrong = request();
  wrong.channel = 9;
  CHECK(controller.start(wrong, level(80), 0).note == "bad_channel");
  CHECK(!controller.pumpOn());
}

TEST(controller_finishes_by_volume) {
  WateringController controller{SafetyLimits()};
  CHECK(controller.start(request(), level(80), 0).type == RunEventType::Started);
  CHECK(controller.valveOpen(1) && !controller.valveOpen(2) && controller.pumpOn());
  RunEvent event;
  CHECK(!controller.update(level(80, 20), 60000, event));
  CHECK(controller.update(level(80, 50.04f), 120000, event));
  CHECK(event.type == RunEventType::Finished && event.note.empty());
  CHECK_NEAR(event.usedLiters, 50, 1e-4);
  CHECK(event.durationS == 120);
  CHECK(!controller.pumpOn());
}

TEST(controller_time_limit_uses_margin) {
  WateringController controller{SafetyLimits()};
  controller.start(request(100, 5), level(80), 0);
  CHECK(controller.timeLimitS() == 360);  // 5 min + 20 %
  RunEvent event;
  CHECK(!controller.update(level(80, 40), 359000, event));
  CHECK(controller.update(level(80, 41), 360000, event));
  CHECK(event.type == RunEventType::Finished && event.note == "time_limit");
}

TEST(controller_stops_on_low_level_no_flow_and_request) {
  RunEvent event;
  WateringController lowLevel{SafetyLimits()};
  lowLevel.start(request(), level(80), 0);
  CHECK(lowLevel.update(level(15, 5), 10000, event) && event.note == "low_level");
  CHECK(event.type == RunEventType::Failed);

  WateringController dry{SafetyLimits()};
  dry.start(request(), level(80), 0);
  CHECK(!dry.update(level(80, 0, 0), 29000, event));
  CHECK(dry.update(level(80, 0, 0), 30000, event) && event.note == "no_flow");

  WateringController stopped{SafetyLimits()};
  stopped.start(request(), level(80), 0);
  stopped.requestStop("button");
  CHECK(stopped.update(level(80, 7), 5000, event));
  CHECK(event.type == RunEventType::Stopped && event.note == "button");
  CHECK_NEAR(event.usedLiters, 7, 1e-4);
}

// ---------------------------------------------------------------- buffer, json, protocol

TEST(buffer_keeps_order_and_drops_oldest) {
  TelemetryBuffer buffer(3);
  for (int i = 1; i <= 4; ++i) buffer.push({0, static_cast<float>(i), 1, SensorKind::Moisture});
  CHECK(buffer.size() == 3 && buffer.dropped() == 1);
  std::vector<Reading> batch = buffer.peek(2);
  CHECK(batch.size() == 2 && batch[0].value == 2 && batch[1].value == 3);
  buffer.commit(2);
  CHECK(buffer.size() == 1 && buffer.peek(5)[0].value == 4);
}

TEST(json_round_trip_and_errors) {
  JsonWriter writer;
  writer.beginObject().key("name").value("Ягідник \"1\"").key("n").value(2.5, 1);
  writer.key("list").beginArray().value(int64_t{1}).value(true).null().endArray().endObject();
  CHECK(writer.str() == "{\"name\":\"Ягідник \\\"1\\\"\",\"n\":2.5,\"list\":[1,true,null]}");
  JsonValue value;
  std::string error;
  CHECK(parseJson(writer.str(), value, error));
  CHECK(value["name"].asString() == "Ягідник \"1\"");
  CHECK(value["list"].items.size() == 3 && value["list"].items[2].isNull());
  CHECK(value["missing"].isNull());
  CHECK(!parseJson("{\"a\":}", value, error));
  CHECK(!parseJson("[1,2", value, error));
  CHECK(parseJson("\"\\u0456\"", value, error) && value.text == "і");
}

TEST(iso_time_both_ways) {
  int64_t ms = 1796725200123LL;  // 2026-12-08T10:20:00.123Z
  CHECK(isoTime(ms) == "2026-12-08T10:20:00.123Z");
  CHECK(parseIsoTime("2026-12-08T10:20:00.123Z") == ms);
  CHECK(parseIsoTime("garbage") == 0);
}

TEST(telemetry_packet_uses_sensor_codes) {
  Config config;
  std::vector<Reading> readings = {{1796725200000LL, 41.234f, 2, SensorKind::Moisture},
                                   {0, 75, 0, SensorKind::Level}};
  std::string json = telemetryJson("p-1", "1.0.0", readings, config);
  JsonValue root;
  std::string error;
  CHECK(parseJson(json, root, error));
  CHECK(root["packetId"].asString() == "p-1");
  const JsonValue& first = root["readings"].items[0];
  CHECK(first["code"].asString() == "M-2" && first["type"].asString() == "moisture");
  CHECK_NEAR(first["value"].asNumber(), 41.23, 1e-6);
  CHECK(root["readings"].items[1]["code"].asString() == "TANK-1");
  CHECK(root["readings"].items[1]["time"].isNull());
}

TEST(poll_answer_is_parsed) {
  PollAnswer answer;
  std::string error;
  std::string body =
      "{\"start\":{\"commandId\":\"abc\",\"zoneId\":\"z\",\"valveChannel\":3,\"planLiters\":120.5,"
      "\"planMinutes\":12},\"stop\":[\"x\",\"y\"],\"serverTime\":\"2026-12-08T10:20:00Z\"}";
  CHECK(parsePoll(body, answer, error));
  CHECK(answer.hasStart && answer.start.commandId == "abc" && answer.start.channel == 3);
  CHECK_NEAR(answer.start.planLiters, 120.5, 1e-4);
  CHECK(answer.stop.size() == 2 && answer.serverTimeMs == 1796725200000LL);
  CHECK(parsePoll("{\"start\":null,\"stop\":[],\"serverTime\":\"\"}", answer, error));
  CHECK(!answer.hasStart);
}

TEST(ack_json_contains_volume_only_at_the_end) {
  RunEvent event;
  event.type = RunEventType::Started;
  CHECK(ackJson(event) == "{\"event\":\"started\"}");
  event.type = RunEventType::Failed;
  event.usedLiters = 3.25f;
  event.note = "no_flow";
  CHECK(ackJson(event) == "{\"event\":\"failed\",\"usedLiters\":3.2,\"note\":\"no_flow\"}" ||
        ackJson(event) == "{\"event\":\"failed\",\"usedLiters\":3.3,\"note\":\"no_flow\"}");
}

// ---------------------------------------------------------------- configuration

TEST(config_values_are_validated) {
  Config config;
  CHECK(setValue(config, "ch1.dry", "2900") == SetResult::Ok && config.channel[0].dryRaw == 2900);
  CHECK(setValue(config, "ch1.dry", "5000") == SetResult::OutOfRange);
  CHECK(setValue(config, "ch1.dry", "abc") == SetResult::BadValue);
  CHECK(setValue(config, "channels", "2.5") == SetResult::BadValue);
  CHECK(setValue(config, "nope", "1") == SetResult::UnknownKey);
  CHECK(setValue(config, "auto.enabled", "off") == SetResult::Ok && !config.autonomy);
  CHECK(setValue(config, "report.ms", "30000") == SetResult::Ok && config.reportMs == 30000);
  setValue(config, "ch2.wet", "3500");
  std::vector<std::string> problems = validate(config);
  CHECK(problems.size() == 1 && problems[0].find("ch2.wet") == 0);
}

TEST(config_round_trip_masks_secrets_in_output) {
  Config config;
  setValue(config, "device.token", "secret-token");
  setValue(config, "ch3.min", "33.5");
  std::string value;
  CHECK(getValue(config, "device.token", value) && value == "******");
  Config restored;
  CHECK(deserialize(restored, serialize(config)) == 0);
  CHECK(restored.deviceToken == "secret-token" && restored.channel[2].minPercent == 33.5f);
  CHECK(deserialize(restored, "channels=9\nbroken line\n# comment\n") == 2);
}

// ---------------------------------------------------------------- node with fakes

struct FakeHal : Hal {
  uint32_t now = 1;
  int64_t clock = 0;
  std::map<int, int> raw = {{1, 2100}, {2, 2100}, {3, 2100}, {4, 2100}};
  float distance = 30;  // about 78 % full
  std::map<int, uint32_t> pulses;
  std::map<int, bool> valves;
  bool pump = false;
  bool button = false;
  uint32_t millis() override { return now; }
  int64_t unixTimeMs() override { return clock; }
  void setUnixTimeMs(int64_t ms) override { clock = ms; }
  int readMoistureRaw(uint8_t ch) override { return raw[ch]; }
  float readTankDistanceCm() override { return distance; }
  uint32_t takeFlowPulses(uint8_t ch) override {
    uint32_t p = pulses[ch];
    pulses[ch] = 0;
    return p;
  }
  void setValve(uint8_t ch, bool open) override { valves[ch] = open; }
  void setPump(bool on) override { pump = on; }
  bool takeStopButton() override {
    bool pressed = button;
    button = false;
    return pressed;
  }
  void restart() override {}
  uint32_t random32() override { return 0xabcdef01; }
};

struct FakeTransport : Transport {
  bool up = true;
  std::vector<std::string> sent;  // "METHOD path body"
  std::string pollBody = "{\"start\":null,\"stop\":[],\"serverTime\":\"2026-12-08T10:20:00Z\"}";
  void configure(const std::string&, const std::string&) override {}
  HttpResponse send(const char* method, const std::string& path,
                    const std::string& body) override {
    HttpResponse response;
    if (!up) {
      response.status = -1;
      return response;
    }
    sent.push_back(std::string(method) + " " + path + " " + body);
    response.status = 200;
    response.body = path.find("/commands") != std::string::npos && body.empty() ? pollBody : "{}";
    return response;
  }
  size_t count(const std::string& part) const {
    size_t n = 0;
    for (const std::string& line : sent) n += line.find(part) != std::string::npos;
    return n;
  }
};

struct MemoryStorage : Storage {
  std::string text;
  bool load(std::string& out) override {
    out = text;
    return !text.empty();
  }
  bool save(const std::string& in) override {
    text = in;
    return true;
  }
};

struct SilentLogger : Logger {
  std::vector<std::string> lines;
  void log(const std::string& line) override { lines.push_back(line); }
};

struct Rig {
  FakeHal hal;
  FakeTransport transport;
  MemoryStorage storage;
  SilentLogger logger;
  Node node{hal, transport, storage, logger};
  Rig() {
    storage.text = "channels=2\nsample.ms=1000\nreport.ms=5000\npoll.ms=2000\nauto.offline_min=1\n";
    node.begin();
  }
  void run(uint32_t ms, uint32_t step = 100) {
    for (uint32_t t = 0; t < ms; t += step) {
      hal.now += step;
      if (hal.valves[1]) hal.pulses[1] += 450 * step / 6000;  // 10 L/min
      node.loop();
    }
  }
};

TEST(node_reports_telemetry_and_syncs_clock) {
  Rig rig;
  rig.run(6000);
  CHECK(rig.transport.count("POST /api/v1/device/telemetry") >= 1);
  CHECK(rig.transport.count("\"code\":\"M-1\"") >= 1);
  CHECK(rig.transport.count("\"code\":\"TANK-1\"") >= 1);
  CHECK(rig.hal.clock > 0);  // time taken from serverTime
  CHECK_NEAR(rig.node.moisture(1), 50, 0.01);
  CHECK(rig.node.buffer().size() == 0);
}

TEST(node_resends_same_packet_after_network_failure) {
  Rig rig;
  rig.transport.up = false;
  rig.run(6000);
  CHECK(rig.node.buffer().size() > 0);
  rig.transport.up = true;
  rig.run(5000);
  CHECK(rig.node.buffer().size() == 0);
  CHECK(rig.transport.count("ESP32-0001-abcdef01-1\"") == 1);
}

TEST(node_executes_server_command_and_acknowledges) {
  Rig rig;
  rig.run(1500);
  rig.transport.pollBody =
      "{\"start\":{\"commandId\":\"cmd7\",\"valveChannel\":1,\"planLiters\":2,\"planMinutes\":1},"
      "\"stop\":[],\"serverTime\":\"2026-12-08T10:20:00Z\"}";
  rig.run(2100);
  rig.transport.pollBody = "{\"start\":null,\"stop\":[],\"serverTime\":\"\"}";
  CHECK(rig.hal.valves[1] && rig.hal.pump);
  CHECK(rig.transport.count("/commands/cmd7/ack {\"event\":\"started\"}") == 1);
  rig.run(13000);  // 2 L at 10 L/min take 12 s
  CHECK(!rig.hal.pump);
  CHECK(rig.transport.count("/commands/cmd7/ack {\"event\":\"finished\",\"usedLiters\":2") == 1);
}

TEST(node_stops_on_server_request) {
  Rig rig;
  rig.run(1500);
  rig.transport.pollBody =
      "{\"start\":{\"commandId\":\"c9\",\"valveChannel\":1,\"planLiters\":50,\"planMinutes\":5},"
      "\"stop\":[],\"serverTime\":\"\"}";
  rig.run(2100);
  rig.transport.pollBody = "{\"start\":null,\"stop\":[\"c9\"],\"serverTime\":\"\"}";
  rig.run(2100);
  CHECK(!rig.hal.pump);
  CHECK(rig.transport.count("/commands/c9/ack {\"event\":\"stopped\"") == 1);
  CHECK(rig.transport.count("\"note\":\"server\"") == 1);
}

TEST(node_stops_on_local_button) {
  Rig rig;
  rig.run(1500);
  rig.node.handleCommand("run 1 50 5");
  rig.run(1000);
  CHECK(rig.hal.pump);
  rig.hal.button = true;
  rig.run(200);
  CHECK(!rig.hal.pump);
  rig.run(2500);  // the report is delivered with the next poll
  CHECK(rig.transport.count("\"result\":\"stopped\"") == 1);
  CHECK(rig.transport.count("\"note\":\"button\"") == 1);
}

TEST(node_waters_locally_when_offline) {
  Rig rig;
  rig.transport.up = false;
  rig.hal.raw[2] = 2700;  // about 17 % moisture, below ch2.min = 30 %
  rig.run(61000, 500);
  CHECK(!rig.node.online());
  CHECK(rig.node.controller().state() == RunState::Watering ||
        rig.node.controller().state() == RunState::Failed);
  // Channel 2 gets no flow in this rig, so the dry run protection must stop it.
  rig.run(31000, 500);
  CHECK(!rig.hal.pump);
  CHECK(rig.node.outboxSize() == 1);  // local run report waits for the network
  rig.transport.up = true;
  rig.run(2500);
  CHECK(rig.transport.count("POST /api/v1/device/local-waterings") == 1);
  CHECK(rig.transport.count("\"result\":\"failed\"") == 1);
}

TEST(console_commands) {
  Rig rig;
  CHECK(rig.node.handleCommand("set ch1.min 25") == "ok (use save to keep after restart)");
  CHECK(rig.node.handleCommand("get ch1.min") == "ch1.min=25");
  CHECK(rig.node.handleCommand("set ch1.min abc").find("error") == 0);
  CHECK(rig.node.handleCommand("set wifi.ssid My Garden WiFi").find("ok") == 0);
  CHECK(rig.node.config().wifiSsid == "My Garden WiFi");
  rig.hal.raw[1] = 3100;
  CHECK(rig.node.handleCommand("calibrate 1 dry") == "ch1.dry = 3100 (use save to keep)");
  CHECK(rig.node.handleCommand("save") == "saved");
  CHECK(rig.storage.text.find("ch1.dry=3100") != std::string::npos);
  rig.node.handleCommand("set ch1.wet 3200");
  CHECK(rig.node.handleCommand("save").find("error: ch1.wet") == 0);
  CHECK(rig.node.handleCommand("status").find("firmware 1.0.0") == 0);
  CHECK(rig.node.handleCommand("frobnicate") == "unknown command, try help");
}

int main() { return minitest::runAll(); }
