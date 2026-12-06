# Kaizen 改善

A personal system that will grow into an assistant, dashboards and smart devices. Right now
it's the skeleton: four parts wired together, plus a floating neural network on screen.

![The network](docs/screenshot.jpg)

| Part | Language | Folder |
|---|---|---|
| Web app | Svelte + TypeScript | [`web/`](web/README.md) |
| Backend API | Go | [`backend/`](backend/README.md) |
| AI / ML service | Python | [`ml/`](ml/README.md) |
| Device firmware | C/C++ (ESP32) | [`firmware/`](firmware/README.md) |
| Contracts between them | OpenAPI, JSON Schema | [`api/`](api/README.md) |

How it fits together, and why: **[docs/architecture.md](docs/architecture.md)**.
Project rules and who writes which part: **[CONTRIBUTING.md](CONTRIBUTING.md)**.
What's protected and what isn't yet: **[SECURITY.md](SECURITY.md)**.

## Tools you need

| Tool | For | Install |
|---|---|---|
| Node.js 22.12+ | web | your package manager or [nvm](https://github.com/nvm-sh/nvm) |
| Go 1.27+ | backend | https://go.dev/dl/ |
| uv | ml (manages Python 3.12 for you) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| PlatformIO | firmware | `uv tool install platformio` |
| make | shortcuts | `sudo apt install make` (Debian/Ubuntu) |
| Docker (optional) | running everything at once | https://docs.docker.com/engine/install/ |

## Quick start

```bash
make setup
```

Then, in separate terminals:

```bash
make dev-ml
```

```bash
make dev-backend
```

```bash
make dev-web
```

Open http://localhost:5173 for the web app, and http://127.0.0.1:8080/api/v1/health to see
the backend checking on the ML service.

Run every check and test (do this before each commit):

```bash
make check
```

`make help` lists all commands.

## Using it

Type into the command line under the network (`help` lists everything):

| Command | Does |
|---|---|
| `plans` | Opens your planner: the network turns to its node and three panels pop out: **tasks** (left), the **calendar** (top right) and the selected **day** (below it) |
| `todo buy milk` | Adds a task without opening anything; `todo` alone lists open tasks |
| `home` or `exit` (or Escape) | Closes the panels, back to the main page |
| `status` | Checks the backend and the ML service |
| `google` / `google sync` | Google Calendar's status / sync it now (setup: **[docs/google-calendar.md](docs/google-calendar.md)**) |

The planner saves to `backend/data/planner.json` in development (git ignores it) and to
the `kaizen-data` volume in Docker.

## Docker

To run everything isolated in containers (no Node, Go or Python needed on the machine),
use `make up`, then open http://127.0.0.1:8080. The same setup moves to a server
unchanged. Installation, backups and moving to a server are covered in
**[deploy/README.md](deploy/README.md)**.

## VS Code

Open `kaizen.code-workspace` (File → Open Workspace from File), and accept the
recommended extensions. Then:

- **Run everything:** Terminal → Run Task → `dev: all` (ML, backend and web, each in its
  own terminal), then open http://localhost:5173.
- **Check before committing:** Terminal → Run Task → `check: all`.
- **Debug:** Run and Debug panel → "Debug backend (Go)", "Debug ML service (Python)" or
  "Debug web app (Chrome)". Breakpoints work in each language.
- **Firmware:** the PlatformIO sidebar (alien icon) has Build, Upload and Monitor.

## Windows

Everything runs natively on Windows, no WSL needed. In PowerShell:

```powershell
winget install -e --id Git.Git
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id GoLang.Go
winget install -e --id astral-sh.uv
winget install -e --id ezwinports.make
winget install -e --id BrechtSanders.WinLibs.POSIX.UCRT
```

Then, in a new terminal: `uv tool install platformio`.

WinLibs is a C++ compiler, needed only for the firmware's unit tests on your PC. Use
**Git Bash** (installed with Git) as your terminal. The Makefile uses bash syntax, and the
VS Code workspace already picks Git Bash on Windows. The ESP32 shows up as a `COM` port,
and PlatformIO finds it by itself. `make up` needs Docker Desktop.

## Learning path

Every file is commented for learning. A good reading order:

1. **TypeScript / Svelte:** `web/src/main.ts` → `App.svelte` → `lib/network/random.ts` →
   `network.ts` → `activity.ts` → `renderer.ts` → `NeuralNetwork.svelte` → the `.test.ts` files.
2. **Go:** `backend/cmd/kaizen-backend/main.go` → `internal/config` → `internal/httpapi` →
   `internal/mlclient` → the `_test.go` files.
3. **Python:** `ml/src/kaizen_ml/app.py` → `__main__.py` → `ml/tests/`.
4. **C/C++:** `firmware/src/main.cpp` → `include/config.h` → `lib/kaizen_core/src/topics.h`
   → `topics.cpp` → `test/test_topics/test_main.cpp`.
