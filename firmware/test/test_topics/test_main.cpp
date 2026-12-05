// Unit tests for lib/kaizen_core, run on your PC with: pio test -e native
//
// Unity is a tiny C test framework. Each test is a void function; RUN_TEST calls it and
// TEST_ASSERT_* records failures. main() lists the tests to run.
#include <unity.h>

#include "topics.h"

using namespace kaizen::topics;

// Unity calls these around every test; nothing to set up yet.
void setUp() {}
void tearDown() {}

void test_heartbeat_topic() {
    TEST_ASSERT_EQUAL_STRING("kaizen/v1/scale-01/heartbeat", heartbeat("scale-01").c_str());
}

void test_telemetry_topic() {
    TEST_ASSERT_EQUAL_STRING("kaizen/v1/scale-01/telemetry/weight",
                             telemetry("scale-01", "weight").c_str());
}

void test_rejects_invalid_device_ids() {
    TEST_ASSERT_FALSE(isValidDeviceId(""));
    TEST_ASSERT_FALSE(isValidDeviceId("Scale-01"));         // uppercase
    TEST_ASSERT_FALSE(isValidDeviceId("scale/01"));         // would add a topic level
    TEST_ASSERT_FALSE(isValidDeviceId("scale+01"));         // MQTT wildcard
    TEST_ASSERT_FALSE(isValidDeviceId(std::string(33, 'a')));  // too long
    TEST_ASSERT_TRUE(isValidDeviceId("devkit-01"));
}

void test_invalid_parts_give_empty_topic() {
    TEST_ASSERT_TRUE(heartbeat("bad id").empty());
    TEST_ASSERT_TRUE(telemetry("scale-01", "#").empty());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_heartbeat_topic);
    RUN_TEST(test_telemetry_topic);
    RUN_TEST(test_rejects_invalid_device_ids);
    RUN_TEST(test_invalid_parts_give_empty_topic);
    return UNITY_END();
}
