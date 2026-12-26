// AquaZone IoT node firmware for ESP32 (Arduino framework).
//
// This file only adapts the platform: GPIO, ADC, interrupts, WiFi, HTTPS,
// NVS storage, BLE and the serial console. All decisions are made by
// aquazone::Node from lib/aquazone_core, which is unit tested on the host.

#include <Arduino.h>
#include <HTTPClient.h>
#include <NimBLEDevice.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <sys/time.h>

#include <deque>
#include <string>

#include "Node.h"
#include "Pins.h"

using namespace aquazone;

namespace {

const uint32_t kWifiRetryMs = 30000;
const uint32_t kEchoTimeoutUs = 30000;  // about 5 m
const uint32_t kDebounceMs = 250;
const int64_t kValidUnixMs = 1600000000000LL;  // the clock is set after NTP or the server
const char* const kBleService = "6e400001-b5a3-f393-e0a9-e50e24dcca9e";
const char* const kBleRx = "6e400002-b5a3-f393-e0a9-e50e24dcca9e";  // phone writes commands
const char* const kBleTx = "6e400003-b5a3-f393-e0a9-e50e24dcca9e";  // node notifies answers

volatile uint32_t flowPulses[4] = {0, 0, 0, 0};
volatile bool stopPressed = false;
volatile uint32_t lastButtonMs = 0;
portMUX_TYPE isrLock = portMUX_INITIALIZER_UNLOCKED;

void IRAM_ATTR onFlow0() { ++flowPulses[0]; }
void IRAM_ATTR onFlow1() { ++flowPulses[1]; }
void IRAM_ATTR onFlow2() { ++flowPulses[2]; }
void IRAM_ATTR onFlow3() { ++flowPulses[3]; }

void IRAM_ATTR onStopButton() {
  uint32_t now = millis();
  if (now - lastButtonMs > kDebounceMs) {
    stopPressed = true;
    lastButtonMs = now;
  }
}

// ---------------------------------------------------------------- hardware

class EspHal : public Hal {
 public:
  void begin(const Config* config) {
    config_ = config;
    analogReadResolution(12);
    void (*handlers[4])() = {onFlow0, onFlow1, onFlow2, onFlow3};
    for (int i = 0; i < 4; ++i) {
      pinMode(pins::kValve[i], OUTPUT);
      digitalWrite(pins::kValve[i], LOW);
      pinMode(pins::kFlow[i], INPUT_PULLUP);
      attachInterrupt(digitalPinToInterrupt(pins::kFlow[i]), handlers[i], FALLING);
    }
    pinMode(pins::kPump, OUTPUT);
    digitalWrite(pins::kPump, LOW);
    pinMode(pins::kTrigger, OUTPUT);
    pinMode(pins::kEcho, INPUT);
    pinMode(pins::kStatusLed, OUTPUT);
    pinMode(pins::kStopButton, INPUT_PULLUP);
    attachInterrupt(digitalPinToInterrupt(pins::kStopButton), onStopButton, FALLING);
  }

  uint32_t millis() override { return ::millis(); }

  int64_t unixTimeMs() override {
    timeval now;
    gettimeofday(&now, nullptr);
    int64_t ms = static_cast<int64_t>(now.tv_sec) * 1000 + now.tv_usec / 1000;
    return ms > kValidUnixMs ? ms : 0;
  }

  void setUnixTimeMs(int64_t unixMs) override {
    timeval value{static_cast<time_t>(unixMs / 1000), static_cast<suseconds_t>(unixMs % 1000 * 1000)};
    settimeofday(&value, nullptr);
  }

  int readMoistureRaw(uint8_t channel) override { return analogRead(pins::kMoisture[channel - 1]); }

  float readTankDistanceCm() override {
    digitalWrite(pins::kTrigger, LOW);
    delayMicroseconds(2);
    digitalWrite(pins::kTrigger, HIGH);
    delayMicroseconds(10);
    digitalWrite(pins::kTrigger, LOW);
    unsigned long echoUs = pulseIn(pins::kEcho, HIGH, kEchoTimeoutUs);
    if (echoUs == 0) return NAN;
    return echoUs * 0.0343f / 2;  // speed of sound 343 m/s, there and back
  }

  uint32_t takeFlowPulses(uint8_t channel) override {
    portENTER_CRITICAL(&isrLock);
    uint32_t pulses = flowPulses[channel - 1];
    flowPulses[channel - 1] = 0;
    portEXIT_CRITICAL(&isrLock);
#ifdef SIMULATED_FLOW
    pulses += simulatedPulses(channel);
#endif
    return pulses;
  }

  void setValve(uint8_t channel, bool open) override {
    valveOpen_[channel - 1] = open;
    digitalWrite(pins::kValve[channel - 1], open ? HIGH : LOW);
  }

  void setPump(bool on) override {
    digitalWrite(pins::kPump, on ? HIGH : LOW);
    digitalWrite(pins::kStatusLed, on ? HIGH : LOW);
  }

  bool takeStopButton() override {
    bool pressed = stopPressed;
    stopPressed = false;
    return pressed;
  }

  void restart() override { ESP.restart(); }
  uint32_t random32() override { return esp_random(); }

 private:
#ifdef SIMULATED_FLOW
  // Wokwi has no flow meter: an open valve gives its nominal flow.
  uint32_t simulatedPulses(uint8_t channel) {
    uint32_t now = ::millis();
    uint32_t elapsed = now - lastSimMs_[channel - 1];
    lastSimMs_[channel - 1] = now;
    if (!valveOpen_[channel - 1] || config_ == nullptr) return 0;
    const ChannelConfig& settings = config_->channel[channel - 1];
    simRemainder_[channel - 1] +=
        settings.nominalFlowLpm * config_->pulsesPerLiter * elapsed / 60000.0f;
    uint32_t whole = static_cast<uint32_t>(simRemainder_[channel - 1]);
    simRemainder_[channel - 1] -= whole;
    return whole;
  }
  uint32_t lastSimMs_[4] = {0, 0, 0, 0};
  float simRemainder_[4] = {0, 0, 0, 0};
#endif
  const Config* config_ = nullptr;
  bool valveOpen_[4] = {false, false, false, false};
};

// ---------------------------------------------------------------- network

class NvsStorage : public Storage {
 public:
  bool load(std::string& text) override { return loadKey("config", text); }
  bool save(const std::string& text) override { return saveKey("config", text); }

  bool loadKey(const char* key, std::string& text) {
    Preferences preferences;
    preferences.begin("aquazone", true);
    String value = preferences.getString(key, "");
    preferences.end();
    text = value.c_str();
    return !text.empty();
  }

  bool saveKey(const char* key, const std::string& text) {
    Preferences preferences;
    preferences.begin("aquazone", false);
    size_t written = preferences.putString(key, text.c_str());
    preferences.end();
    return written == text.size();
  }
};

class EspTransport : public Transport {
 public:
  void configure(const std::string& baseUrl, const std::string& deviceToken) override {
    baseUrl_ = baseUrl;
    token_ = deviceToken;
    while (!baseUrl_.empty() && baseUrl_.back() == '/') baseUrl_.pop_back();
  }

  void setCaCertificate(const std::string& pem) { caPem_ = pem; }

  HttpResponse send(const char* method, const std::string& path, const std::string& body) override {
    HttpResponse response;
    response.status = -1;
    if (WiFi.status() != WL_CONNECTED) return response;
    bool secure = baseUrl_.rfind("https://", 0) == 0;
    if (secure && caPem_.empty()) {
      response.status = -2;  // refuse HTTPS without a trusted CA: no blind TLS
      return response;
    }
    WiFiClient plain;
    WiFiClientSecure tls;
    if (secure) tls.setCACert(caPem_.c_str());
    HTTPClient http;
    http.setTimeout(5000);
    std::string url = baseUrl_ + path;
    bool started = secure ? http.begin(tls, url.c_str()) : http.begin(plain, url.c_str());
    if (!started) return response;
    http.addHeader("X-Device-Token", token_.c_str());
    http.addHeader("Accept", "application/json");
    if (!body.empty()) http.addHeader("Content-Type", "application/json");
    int status = body.empty() ? http.sendRequest(method)
                              : http.sendRequest(method, (uint8_t*)body.data(), body.size());
    response.status = status;
    if (status > 0) response.body = http.getString().c_str();
    http.end();
    return response;
  }

 private:
  std::string baseUrl_;
  std::string token_;
  std::string caPem_;
};

class SerialLogger : public Logger {
 public:
  void log(const std::string& line) override {
    Serial.printf("[%lu] %s\n", static_cast<unsigned long>(::millis() / 1000), line.c_str());
  }
};

// ---------------------------------------------------------------- BLE settings channel

// Lines written by the mobile app are queued here and handled in loop(),
// because the BLE callback runs in another FreeRTOS task.
std::deque<std::string> bleLines;
SemaphoreHandle_t bleLock = nullptr;
NimBLECharacteristic* bleTx = nullptr;

class BleCommandCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic) override {
    std::string line = characteristic->getValue();
    xSemaphoreTake(bleLock, portMAX_DELAY);
    if (bleLines.size() < 8) bleLines.push_back(line);
    xSemaphoreGive(bleLock);
  }
};

void startBle(const std::string& name) {
  bleLock = xSemaphoreCreateMutex();
  NimBLEDevice::init(name);
  NimBLEDevice::setSecurityAuth(true, true, true);  // bonding with passkey (MITM protection)
  NimBLEDevice::setSecurityPasskey(123456);
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_DISPLAY_ONLY);
  NimBLEServer* server = NimBLEDevice::createServer();
  NimBLEService* service = server->createService(kBleService);
  NimBLECharacteristic* rx = service->createCharacteristic(
      kBleRx, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_ENC);
  rx->setCallbacks(new BleCommandCallbacks());
  bleTx = service->createCharacteristic(kBleTx, NIMBLE_PROPERTY::NOTIFY);
  service->start();
  NimBLEDevice::getAdvertising()->addServiceUUID(kBleService);
  NimBLEDevice::getAdvertising()->start();
}

bool takeBleLine(std::string& line) {
  if (bleLock == nullptr) return false;
  xSemaphoreTake(bleLock, portMAX_DELAY);
  bool has = !bleLines.empty();
  if (has) {
    line = bleLines.front();
    bleLines.pop_front();
  }
  xSemaphoreGive(bleLock);
  return has;
}

void bleAnswer(const std::string& text) {
  if (bleTx == nullptr) return;
  const size_t chunk = 180;  // fits a typical negotiated MTU
  for (size_t pos = 0; pos < text.size(); pos += chunk) {
    bleTx->setValue(text.substr(pos, chunk));
    bleTx->notify();
  }
}

// ---------------------------------------------------------------- application

EspHal hal;
EspTransport transport;
NvsStorage storage;
SerialLogger logger;
Node node(hal, transport, storage, logger);
std::string serialLine;
std::string caCapture;
bool capturingCa = false;
uint32_t lastWifiAttemptMs = 0;
bool ntpStarted = false;

void maintainWifi() {
  const Config& config = node.config();
  if (config.wifiSsid.empty()) return;
  if (WiFi.status() == WL_CONNECTED) {
    if (!ntpStarted) {
      configTime(0, 0, "pool.ntp.org", "time.google.com");
      ntpStarted = true;
      logger.log(std::string("WiFi connected, IP ") + WiFi.localIP().toString().c_str());
    }
    return;
  }
  if (lastWifiAttemptMs != 0 && ::millis() - lastWifiAttemptMs < kWifiRetryMs) return;
  lastWifiAttemptMs = ::millis();
  WiFi.mode(WIFI_STA);
  WiFi.begin(config.wifiSsid.c_str(), config.wifiPassword.c_str());
  logger.log("WiFi: connecting to " + config.wifiSsid);
}

// "ca" starts capturing a PEM certificate line by line until its END line.
std::string handleLine(const std::string& line) {
  if (capturingCa) {
    caCapture += line + "\n";
    if (line.find("-----END CERTIFICATE-----") == std::string::npos) return "";
    capturingCa = false;
    transport.setCaCertificate(caCapture);
    return storage.saveKey("ca", caCapture) ? "CA certificate saved" : "error: storage";
  }
  if (line == "ca") {
    capturingCa = true;
    caCapture.clear();
    return "paste the PEM certificate";
  }
  if (line.rfind("set ", 0) == 0) ntpStarted = false;  // WiFi settings may have changed
  return node.handleCommand(line);
}

void readSerial() {
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\r') continue;
    if (c != '\n') {
      if (serialLine.size() < 512) serialLine += c;
      continue;
    }
    std::string answer = handleLine(serialLine);
    if (!answer.empty()) Serial.println(answer.c_str());
    serialLine.clear();
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  hal.begin(&node.config());
  node.begin();
  std::string ca;
  if (storage.loadKey("ca", ca)) transport.setCaCertificate(ca);
  startBle("AquaZone-" + node.config().serial);
  logger.log("type help in the serial monitor or use the mobile app over BLE");
}

void loop() {
  maintainWifi();
  readSerial();
  std::string line;
  while (takeBleLine(line)) bleAnswer(handleLine(line));
  node.loop();
  delay(10);
}
