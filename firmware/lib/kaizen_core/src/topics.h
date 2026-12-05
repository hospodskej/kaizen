// topics.h: builds MQTT topic names that follow the contract in api/mqtt/README.md.
//
// This file only *declares* the functions (their names and types). The code that does
// the work is in topics.cpp. Splitting declaration (.h) from definition (.cpp) is how
// C++ lets many files use a function while compiling its body only once.
#pragma once

#include <string>
#include <string_view>

namespace kaizen::topics {

// True when id is a valid device id: 1-32 characters from [a-z0-9-].
// std::string_view is a cheap read-only "window" onto text, with no copying.
bool isValidDeviceId(std::string_view id);

// "kaizen/v1/<id>/heartbeat", or an empty string if the id is invalid.
// Returning "" instead of a bad topic means a typo can never publish to the wrong place.
std::string heartbeat(std::string_view deviceId);

// "kaizen/v1/<id>/telemetry/<sensor>", or "" if either part is invalid.
std::string telemetry(std::string_view deviceId, std::string_view sensor);

}  // namespace kaizen::topics
