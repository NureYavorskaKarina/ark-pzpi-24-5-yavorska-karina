// Wiring of the AquaZone node on an ESP32 DevKit v1 board.
#pragma once

#include <cstdint>

namespace pins {

// Capacitive soil moisture sensors: ADC1 inputs (ADC2 does not work with WiFi).
const uint8_t kMoisture[4] = {36, 39, 34, 35};
// Hall effect flow meters (YF-S201), one per zone, on interrupt capable pins.
const uint8_t kFlow[4] = {25, 26, 27, 14};
// Relays (through drivers) of the zone solenoid valves and of the pump.
const uint8_t kValve[4] = {16, 17, 18, 19};
const uint8_t kPump = 23;
// HC-SR04 ultrasonic level sensor above the tank; ECHO through a 5 V -> 3.3 V divider.
const uint8_t kTrigger = 5;
const uint8_t kEcho = 4;
// Local emergency stop button to GND.
const uint8_t kStopButton = 13;
const uint8_t kStatusLed = 2;

}  // namespace pins
