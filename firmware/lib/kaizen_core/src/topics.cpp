// topics.cpp: definitions of the functions declared in topics.h.
#include "topics.h"

namespace kaizen::topics {

namespace {  // an anonymous namespace: these helpers are private to this file

constexpr std::string_view kPrefix = "kaizen/v1/";

// Same character rules apply to device ids and sensor names.
bool isValidSegment(std::string_view s) {
    if (s.empty() || s.size() > 32) {
        return false;
    }
    for (char c : s) {  // range-based for loop: visit each character
        const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-';
        if (!ok) {
            return false;
        }
    }
    return true;
}

}  // namespace

bool isValidDeviceId(std::string_view id) {
    return isValidSegment(id);
}

std::string heartbeat(std::string_view deviceId) {
    if (!isValidDeviceId(deviceId)) {
        return {};  // {} builds an empty std::string
    }
    std::string topic(kPrefix);
    topic.append(deviceId);
    topic.append("/heartbeat");
    return topic;
}

std::string telemetry(std::string_view deviceId, std::string_view sensor) {
    if (!isValidDeviceId(deviceId) || !isValidSegment(sensor)) {
        return {};
    }
    std::string topic(kPrefix);
    topic.append(deviceId);
    topic.append("/telemetry/");
    topic.append(sensor);
    return topic;
}

}  // namespace kaizen::topics
