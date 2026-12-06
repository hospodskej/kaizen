# Architecture

Kaizen is a **monorepo**: one repository, four independent parts, each in the language
best suited to its job. They talk only through written contracts in `api/`.

```
                 ┌──────────────────────────── browser / phone ────────────────────────┐
                 │ web/  Svelte + TypeScript                                            │
                 └───────────────┬──────────────────────────────────────────────────────┘
                                 │ HTTP + JSON  /api/v1/...      contract: api/http/backend.yaml
                 ┌───────────────▼────────────────┐
                 │ backend/  Go                   │  HTTP + JSON (internal)  ┌──────────────────┐
                 │ the only public entry point    │─────────────────────────►│ ml/  Python      │
                 │ owns the data, serves the web  │  contract: api/http/ml   │ models, analysis │
                 └───────────────▲────────────────┘                          └──────────────────┘
                                 │ MQTT (subscribe)
                 ┌───────────────┴────────────────┐
                 │ MQTT broker (Mosquitto)        │
                 └───────────────▲────────────────┘
                                 │ MQTT over Wi-Fi (publish)    contract: api/mqtt/
                 ┌───────────────┴────────────────┐
                 │ firmware/  C/C++ on ESP32      │
                 └────────────────────────────────┘
```

## The parts

| Folder | Language | Job | Talks to |
|---|---|---|---|
| `web/` | Svelte + TypeScript | Everything you see. No business logic beyond presentation. | backend (HTTP) |
| `backend/` | Go | The single public entry point: authentication (later), validation, the database (later), orchestration. Serves the built web app in production. | ml (HTTP), broker (MQTT) |
| `ml/` | Python | AI and ML: models, predictions, analysis, LLM calls (later). Stateless; asks nothing of anyone. | nobody (it only answers the backend) |
| `firmware/` | C/C++ (ESP32) | Sensors and actuators. Publishes readings, obeys commands. | broker (MQTT) |
| `api/` | YAML / JSON Schema | The contracts between the parts. | — |
| `deploy/` | Docker Compose | Runs backend + ml + broker together, identically on a laptop or a server ([deploy/README.md](../deploy/README.md)). | — |

## Rules

1. **The backend is the only door.** Browsers and devices never reach `ml/` or the
   database. Security (auth, validation, rate limits) lives in one place.
2. **Contracts first.** To add or change how two parts talk, edit `api/` first, then the
   code on both sides. The web's TypeScript types are generated from the contract
   (`make api`), so the compiler catches mismatches.
3. **Parts are independent.** Each has its own toolchain, tests, README and Dockerfile, and
   can be built, tested and run alone. No part imports another part's code.
4. **Logic separate from plumbing.** In every part, keep the real logic in small, pure,
   testable units (Go packages under `internal/`, Python modules, `firmware/lib/`, TS
   modules under `web/src/lib/`) and keep entry points thin (`main.go`, `main.cpp`,
   `App.svelte`, `app.py`).
5. **Localhost by default.** Every service listens on 127.0.0.1 unless configured
   otherwise; Docker publishes the backend on loopback only. Remote access goes through
   Tailscale, never through an open port.

## How the parts talk

| From → To | Transport | Why this choice |
|---|---|---|
| web → backend | HTTP + JSON, REST-style under `/api/v1` | Universal, easy to debug with a browser or `curl`. Later: Server-Sent Events or WebSocket for live updates. |
| backend → ml | HTTP + JSON | Simplest thing that works and easy to learn. Switch to gRPC only if calls become frequent or need streaming. |
| backend → Google Calendar | HTTPS + JSON, OAuth 2.0 | Two-way calendar sync, from the backend only (the browser never holds Google's key). See [google-calendar.md](google-calendar.md). |
| firmware → backend | MQTT through Mosquitto | Built for small devices on flaky Wi-Fi: tiny overhead, devices just publish, the broker buffers and fans out. |

## Ports (development)

| Service | Address |
|---|---|
| web (Vite dev server) | http://localhost:5173 (proxies `/api` to the backend) |
| backend | http://127.0.0.1:8080 |
| ml | http://127.0.0.1:8001 |
| MQTT broker | 127.0.0.1:1883 |

## Development workflow

Four terminals, one per service you're working on (you rarely need all four):

```
make dev-ml        # Python service
make dev-backend   # Go API, talks to ml
make dev-web       # Svelte with live reload, proxies /api to the backend
make fw-flash && make fw-monitor   # ESP32 plugged in over USB
```

`make check` runs every part's type checks, linters and tests. Run it before each commit.

## Where future features go

| Feature | Lives in |
|---|---|
| A new screen or visual | `web/src/lib/<feature>/` + a route or component |
| A new API endpoint | contract in `api/http/backend.yaml` → handler in `backend/internal/httpapi` → logic in its own `backend/internal/<feature>` package |
| Data storage | `backend/internal/store` (PostgreSQL or SQLite, chosen with the first feature that needs it) |
| A model or AI capability | `ml/src/kaizen_ml/<feature>/` + an endpoint in `api/http/ml.yaml`, called through `backend/internal/mlclient` |
| A new device or sensor | contract in `api/mqtt/` → logic in `firmware/lib/` (tested on the host) → glue in `firmware/src/` → subscriber in `backend/internal/devices` |

## Security

Details, the threat model and the checklist for every change: [SECURITY.md](../SECURITY.md).

- **Now:** loopback-only services, a strict Content Security Policy and CSRF protection on
  the backend, validated and size-limited input, dependency scanning in CI, no secrets in
  the repo (`.env` is git-ignored), containers run as non-root with read-only filesystems
  and no Linux capabilities.
- **Before the first real device:** MQTT username/password per device, topic ACLs (each
  device may only publish to its own `kaizen/v1/<id>/...` topics), TLS, devices on a
  separate VLAN without internet access.
- **Before anything is reachable from another machine:** authentication on the backend
  and Tailscale (`tailscale serve`) for HTTPS. Never port-forward on the router.

## Decisions

| Decision | Reason |
|---|---|
| Monorepo | One place for contracts, one `make check`, atomic changes across parts. |
| Go for the backend | Fast, simple concurrency, a single static binary, a strong standard library (the skeleton has zero third-party dependencies). |
| Python for ML | The ML ecosystem (NumPy, PyTorch, scikit-learn, LLM SDKs) lives there. |
| PlatformIO + Arduino framework for the ESP32 | Beginner-friendly C++ API on top of Espressif's ESP-IDF; reproducible toolchain; portable code in `lib/` is unit-tested on the PC. |
| OpenAPI for HTTP contracts | Readable, standard, generates types and docs. |
| Svelte 5 + Vite | Small, fast, little boilerplate; Vite gives instant reload. |
