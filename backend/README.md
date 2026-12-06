# backend: Go

The single public entry point. Serves `/api/v1/...` and, in production, the built web app.
Calls the ML service over HTTP; will subscribe to device messages over MQTT.

```bash
go run ./cmd/kaizen-backend          # http://127.0.0.1:8080
go test ./...                        # tests
go vet ./... && gofmt -l .           # static checks (gofmt -w . to fix formatting)
go build -o bin/kaizen-backend ./cmd/kaizen-backend
kaizen-backend healthcheck           # exit 0 if the running server answers (Docker uses it)
```

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `KAIZEN_ADDR` | `127.0.0.1:8080` | Where to listen. Localhost only by default. |
| `KAIZEN_ML_URL` | `http://127.0.0.1:8001` | Base URL of the ML service. |
| `KAIZEN_WEB_DIR` | *(empty)* | Folder with the built web app to serve at `/` (e.g. `../web/dist`). |
| `KAIZEN_GOOGLE_CLIENT_ID`, `KAIZEN_GOOGLE_CLIENT_SECRET` | *(empty)* | Google Calendar sync (both or neither); see [../docs/google-calendar.md](../docs/google-calendar.md). |
| `KAIZEN_GOOGLE_REDIRECT_URL` | `http://127.0.0.1:8080/api/v1/google/callback` | Where Google sends the browser back; must match Google Cloud Console exactly. |
| `KAIZEN_DATA_DIR` | `data` | Folder for personal data (the planner's `planner.json`). Created with owner-only permissions; git ignores `backend/data/`. |

## Layout

```
cmd/kaizen-backend/main.go   entry point: config → wiring → run, graceful shutdown
internal/                    private packages (Go forbids importing them from outside)
  atomicfile/                saving files safely: never half-written, owner-only
  calsync/                   two-way sync between the planner's calendar and Google
  commands/                  what the web app's command line can do (help, status...)
  config/                    environment variables → Config
  google/                    signing in with Google (OAuth 2.0 + PKCE), Calendar API calls
  healthcheck/               the `healthcheck` command: probe the running server
  httpapi/                   routes, handlers, middleware
  mlclient/                  calls to the Python ML service
  planner/                   tasks and calendar events: validation + a JSON file store
  version/                   build version (set at build time)
```

New features get their own package under `internal/` (e.g. `internal/tasks`), with the
HTTP handler in `httpapi` staying thin. `internal/commands` is the worked example: the
contract in `api/http/backend.yaml`, the logic in `commands/`, a short handler in
`httpapi/commands.go`, and tests for both.

To add a command to the command line, add one `r.add(...)` line in
`commands.NewRunner` and a test; `help` lists it automatically. No third-party dependencies so far: add one only
when the standard library genuinely isn't enough.
