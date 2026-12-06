# Kaizen: project conventions

Monorepo with four independent parts plus shared contracts. Read `docs/architecture.md`
before changing structure.

| Part | Stack | Check |
|---|---|---|
| `web/` | Svelte 5 (runes) + TypeScript (strict) + Vite | `npm run check && npm test` |
| `backend/` | Go 1.27, standard library first | `gofmt -l . && go vet ./... && go test ./...` |
| `ml/` | Python 3.12, FastAPI, uv | `uv run ruff check . && uv run ruff format --check . && uv run pytest` |
| `firmware/` | C/C++17, PlatformIO, Arduino on ESP32 | `pio test -e native && pio run -e esp32dev` |

`make check` runs all of them. It must be green before every commit.

## Who writes what

Every part (`web/`, `backend/`, `ml/`, `firmware/`, `api/`) may be written for the owner,
who is learning these languages by reading the code. So the comments are part of the
deliverable: explain *why* things are done, and name each language concept briefly the
first time it appears in a file (see "Comments teach" below).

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
- **Secure by default, in every change.** Follow the checklist in `SECURITY.md` (validate
  all input, size limits, no state changes on GET, no secrets in the repo, logs or tests,
  containers non-root and read-only). New security headers, auth or network exposure need
  tests. `make audit` must stay clean, and `SECURITY.md` is updated whenever a
  protection or a known gap changes.
- **Visual changes:** check phone (390 px) and desktop (1440 px) with Playwright
  screenshots, with no console errors.
- No tool, assistant or generator attribution anywhere in the repo, commits or PRs.
