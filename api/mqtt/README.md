# MQTT contract

Devices (the ESP32 firmware) and the backend never talk directly: they both connect to
the MQTT broker (Mosquitto). Devices **publish** to topics; the backend **subscribes**.
Commands to devices go the other way.

## Topic layout

```
kaizen/v1/<device-id>/<channel>[/<name>]
```

- `device-id`: lowercase letters, digits and `-`, 1–32 characters (e.g. `scale-01`).
- `channel`: one of the channels below.

| Topic | Direction | Payload | Purpose |
|---|---|---|---|
| `kaizen/v1/<id>/heartbeat` | device → backend | `schemas/heartbeat.schema.json` | "I'm alive", every 60 s |
| `kaizen/v1/<id>/telemetry/<sensor>` | device → backend | defined per sensor when added | Sensor readings |
| `kaizen/v1/<id>/command/<name>` | backend → device | defined per command when added | Ask a device to do something |

Rules:
- Payloads are UTF-8 JSON objects, at most 1 KB.
- Every payload carries `"v": 1` (payload schema version).
- The firmware builds topic names with `firmware/lib/kaizen_core` (tested on your PC), so
  a typo can't silently send data to the wrong topic.

## Security (before the first real device)

Per-device username/password and topic ACLs on the broker, TLS on the device network,
devices on their own VLAN without internet access. See `docs/architecture.md`.
