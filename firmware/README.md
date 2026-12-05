# firmware: C/C++ for the ESP32

Runs on an ESP32 dev board (ESP32-WROOM-32, e.g. "ESP32 DevKit V1"). Built with
[PlatformIO](https://platformio.org/) and the Arduino framework.

Right now it blinks the on-board LED and prints its MQTT heartbeat topic over USB serial.
Wi-Fi and MQTT come with the first real feature.

```bash
uv tool install platformio       # once (or: pip install platformio)
pio run -e esp32dev              # build
pio run -e esp32dev -t upload    # build + flash (board on USB)
pio device monitor               # serial output at 115200 baud (Ctrl+C to quit)
pio test -e native               # unit tests on your PC, no board needed
```

On Linux, if flashing fails with "permission denied" on `/dev/ttyUSB0`, add yourself to
the `dialout` group (`sudo usermod -aG dialout $USER`, then log out and in).

## Layout

```
platformio.ini           build environments: esp32dev (the board), native (your PC, tests)
include/config.h         compile-time settings: device id, pins, timings
src/main.cpp             setup() + loop(): hardware glue only
lib/kaizen_core/         portable C++ (no Arduino), shared logic, unit-tested on the PC
  src/topics.h/.cpp      builds MQTT topic names per ../api/mqtt/README.md
test/test_topics/        Unity tests for kaizen_core
```

Rule of thumb: anything that can be plain C++ (parsing, validation, calculations, state
machines) goes into `lib/` with tests. `src/` only touches hardware.
