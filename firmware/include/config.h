// config.h: compile-time settings for the firmware.
//
// A header (.h) file is pasted into every .cpp file that #includes it. `#pragma once`
// makes sure it is only pasted once per file, even if included several times.
#pragma once

// constexpr: a constant computed at compile time. It takes no RAM at run time, which
// matters on a microcontroller with ~320 KB of it.
#include <cstdint>

namespace kaizen::config {

// Identifies this device in MQTT topics (see api/mqtt/README.md). Must match
// [a-z0-9-]{1,32}. Later this will come from flash storage instead of being hard-coded.
constexpr const char* kDeviceId = "devkit-01";

// GPIO pin of the on-board LED. On most ESP32 DevKit boards it is GPIO 2.
constexpr uint8_t kLedPin = 2;

// How often the LED toggles, in milliseconds.
constexpr uint32_t kBlinkIntervalMs = 500;

// Serial (USB) speed. Must match monitor_speed in platformio.ini.
constexpr uint32_t kSerialBaud = 115200;

}  // namespace kaizen::config
