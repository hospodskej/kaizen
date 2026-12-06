# Kaizen: project conventions

Monorepo with four independent parts plus shared contracts. Read `docs/architecture.md`
before changing structure.

| Part | Stack | Check |
|---|---|---|
| `web/` | Svelte 5 (runes) + TypeScript (strict) + Vite | `npm run check && npm test` |
| `backend/` | Go 1.24, standard library first | `gofmt -l . && go vet ./... && go test ./...` |
| `ml/` | Python 3.12, FastAPI, uv | `uv run ruff check . && uv run ruff format --check . && uv run pytest` |
| `firmware/` | C/C++17, PlatformIO, Arduino on ESP32 | `pio test -e native && pio run -e esp32dev` |

`make check` runs all of them. It must be green before every commit.

## Who writes what

The owner is learning by building: **they write `backend/`, `ml/` and `firmware/`
themselves**, and they design the HTTP and MQTT contracts in `api/`.

- Other contributions are limited to `web/` (the frontend and all visuals) and to tooling,
  Docker and docs.
- In the owner's parts, only explain, review or point out bugs. Don't write or change their
  code unless they ask for that specific change.
- When the frontend needs data the backend doesn't serve yet, propose the endpoint as an
  `api/http/backend.yaml` change for the owner to accept and implement. Meanwhile, build
  the UI against the contract with fake data in tests.

## Rules

- **Contracts first:** any change to how parts talk starts in `api/` (OpenAPI for HTTP,
  `api/mqtt/` for MQTT). After editing `api/http/backend.yaml`, run `make api` to
  regenerate `web/src/lib/api/schema.d.ts`, and update the Go and Python mirrors.
- **The backend is the only public entry point.** Web and devices never call `ml/`
  directly. Services listen on 127.0.0.1 by default.
- **No part imports another part's code.** Shared knowledge lives in `api/`.
- **Logic separate from plumbing**, with tests for the logic:
  - web: `.ts` modules under `src/lib/<feature>/`; `.svelte` files only wire and display.
    All backend calls go through `src/lib/api/client.ts`.
  - backend: one package per feature under `internal/`; `httpapi` handlers stay thin;
    `cmd/` only wires.
  - ml: model code free of HTTP; `app.py` endpoints stay thin.
  - firmware: portable C++ in `lib/` (unit-tested with `pio test -e native`); `src/` only
    touches hardware. No `delay()` in `loop()`: keep it non-blocking.
- **Comments teach.** The owner is learning these languages: explain *why*, and briefly
  name language concepts the first time they appear in a file.
- **Dependencies:** add one only when the standard library or existing tools genuinely
  aren't enough; pin exact versions (lockfiles are committed).
- **Security:** no secrets in the repo (`.env` is git-ignored); before devices go live,
  MQTT needs per-device credentials, ACLs and TLS (see `deploy/mosquitto/mosquitto.conf`).
- **Visual changes:** check phone (390 px) and desktop (1440 px) with Playwright
  screenshots, with no console errors.
- No tool, assistant or generator attribution anywhere in the repo, commits or PRs.
