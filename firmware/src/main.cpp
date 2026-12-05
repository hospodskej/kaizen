// main.cpp: the firmware's entry point.
//
// An Arduino-style program has two functions instead of main():
//   setup() runs once after power-on or reset,
//   loop()  then runs forever, over and over.
//
// For now the device only blinks its LED and reports over USB serial which MQTT topic it
// will use. Wi-Fi and MQTT come with the first real feature.
#include <Arduino.h>

#include "config.h"
#include "topics.h"  // from lib/kaizen_core: shared, unit-tested logic

namespace {

// State that must survive between loop() calls lives outside the function.
uint32_t lastToggleMs = 0;
bool ledOn = false;

}  // namespace

void setup() {
    Serial.begin(kaizen::config::kSerialBaud);
    pinMode(kaizen::config::kLedPin, OUTPUT);

    const std::string topic = kaizen::topics::heartbeat(kaizen::config::kDeviceId);
    Serial.printf("Kaizen firmware %s, device %s\n", KAIZEN_FIRMWARE_VERSION,
                  kaizen::config::kDeviceId);
    Serial.printf("Heartbeat topic: %s\n", topic.empty() ? "(invalid device id!)" : topic.c_str());
}

void loop() {
    // Non-blocking blink: instead of delay(), which freezes the whole CPU, check the time
    // and act when the interval has passed. This keeps loop() free for Wi-Fi, sensors and
    // MQTT later. millis() counts milliseconds since boot.
    const uint32_t now = millis();
    if (now - lastToggleMs >= kaizen::config::kBlinkIntervalMs) {
        lastToggleMs = now;
        ledOn = !ledOn;
        digitalWrite(kaizen::config::kLedPin, ledOn ? HIGH : LOW);
    }
}
