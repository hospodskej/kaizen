# Kaizen 改善

A self-hosted personal HUD built around an assistant: nutrition, training, goals and
deadlines in one place. You open it on your phone (installable app), laptop or a wall
display. It briefs you on what needs attention, and a command bar logs things the way you'd
say them.

![HUD on a 1080p wall display](docs/screenshots/hud-wall.jpg)

<p>
  <img src="docs/screenshots/hud-phone.jpg" width="24%" alt="HUD on a phone">
  <img src="docs/screenshots/log-phone.jpg" width="24%" alt="Logging a meal">
  <img src="docs/screenshots/workout-phone.jpg" width="24%" alt="Live workout logging">
  <img src="docs/screenshots/core.gif" width="26%" alt="The animated assistant core">
</p>

**Status: Phase 1 complete** (core + dashboard with manual entry). Calendar sync, the AI
assistant and voice/kiosk mode come next. See [PLAN.md](PLAN.md).

## What it does

- **Home**: deliberately minimal. The neural core fills the page, with four live readouts
  around it (fuel left, next deadline, last workout, weight), a short briefing and the
  command bar. The network tilts toward your cursor and visibly "thinks" while a command
  runs. **All panels** (`/overview`) shows everything at once.
- **Overview HUD**: an animated assistant core (a rotating neural mesh with lightning discharges)
  with a plain-language briefing: overdue and today's deadlines, fuel left, new personal
  bests, weight trend, goals falling behind. The panels around it cover today's macros vs
  targets, the last workout and key-lift e1RM trends, deadlines for the next 7 days (overdue
  in red), goal progress with pace, and an 8-week body-weight trend. Panels refresh in place
  after every change and every 5 minutes.
- **Command bar**: `200g chicken breast`, `oats 80`, `weight 82.4`, `weight 130 muscle 80`,
  `task essay draft fri #uni`, `today`, `help`. Press `/` to focus it.
- **Fuel**: 157-food library (macros per 100 g), search ranked by what you eat most,
  search → tap → grams → log in a few seconds. Day view, editable entries, your own foods.
  Daily targets with history (past days are judged against the targets of that day).
  Weigh-ins can carry smart-scale muscle mass or body fat %. The HUD tracks muscle
  over 4 weeks, and the briefing warns if it drops on a cut. A body profile suggests
  targets: BMR from Katch–McArdle (lean mass) when composition is known, else
  Mifflin–St Jeor, × activity, adjusted for your aim
  (aggressive cut, cut, maintain or bulk), with protein and fat scaled to a healthy
  reference weight. It follows your 7-day average weight, and the briefing tells you when
  your targets have drifted.
- **PSMF blocks**: plan a protein-sparing modified fast (2–12 weeks) with a diet break at
  maintenance afterwards. Targets switch automatically on each phase change (PSMF macros:
  protein for lean mass, ~40 g carbs, ~25 g fat). The briefing counts the days and reminds
  you about electrolytes, and the muscle-loss warning knows that early scale "muscle" drops
  are glycogen and water. Plan or stop it in Fuel → Profile, or with a [psmf] section in
  profile.toml.
  Macros are snapshotted per entry, so editing a food never rewrites history.
- **Training**: routines with target sets and rep ranges. Live sessions show last time's
  numbers and suggest the next load. One tap logs a set (with +/− steppers, RPE and warm-up
  flags), plus a rest timer. e1RM-based personal records, key-lift trends, exercise
  history, and a body-weight log with a 7-day average.
- **Plan**: tasks typed naturally (`call mum tomorrow 18:00`, `report 5.12. #work`,
  `exam in 3 days`), grouped into overdue / today / tomorrow / next 7 days / later, with
  one-tap completion. Goals are manual or **linked** to your data (lift e1RM, top set, body
  weight, 7-day protein/kcal average, workouts per week) and update themselves, with an
  ahead / on-track / behind pace.
- **Installable** on your phone's home screen (PWA), with an offline fallback screen.
- **Scales** from a phone to a 4-column layout that fits a 1080p wall display.

## Quick start (local)

Requirements: [uv](https://docs.astral.sh/uv/) (it fetches Python 3.12 for you) and `make`.

```bash
make dev
```

That one command:
1. installs dependencies from the lockfile,
2. creates `.env` with a fresh secret key (first run only),
3. runs database migrations,
4. seeds the food library, asks you to create your login, and loads 8 weeks of realistic
   demo data into the empty account,
5. serves the app on <http://127.0.0.1:8000> with auto-reload.

**Your own setup instead of demo data:** copy `profile.example.toml` to `profile.toml`
(git-ignored) and fill in your body stats, routines, key lifts, goals and tasks. On a fresh
setup `make dev` then applies it automatically, and also writes your time zone into `.env`.
On an existing install, run:

```bash
uv run kaizen profile apply
```

It's safe to re-run: your profile and targets update, and nothing is duplicated.

Want a completely empty account? Create the user before the first `make dev`:

```bash
make setup env migrate
```

```bash
uv run kaizen user create yourname
```

```bash
make run
```

Set `KAIZEN_TZ` in `.env` to your time zone (e.g. `Europe/Prague`). It defines "today".

### CLI

```bash
uv run kaizen --help
```

| Command | What it does |
|---|---|
| `kaizen init [--demo-if-empty]` | Idempotent first-run setup: food library, first user, optional demo data |
| `kaizen user create <name>` | Create the login user (prompts for a password, min 12 chars) |
| `kaizen user passwd <name>` | Change the password and sign out every device |
| `kaizen profile apply [file]` | Set up or update an account from `profile.toml` |
| `kaizen demo [name]` | Load demo data into an account that has no data yet |
| `kaizen backup [path]` | Consistent copy of the SQLite database (safe while running) |

## Tests and linting

```bash
make test
```

```bash
make lint
```

`make check` runs both, and `make fmt` auto-fixes formatting. The suite (130+ tests)
covers services, routes, auth/CSRF, the migration chain against the models, the command
grammar, the date parser and the demo dataset.

## Deploy with Docker

Read [SECURITY.md](SECURITY.md) first. The short version: loopback only, reached via
Tailscale.

1. Create `.env` from the example and set a real secret, your time zone and your tailnet
   host name:
   ```bash
   cp .env.example .env
   ```
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
2. Build and start. Migrations and the food library run automatically on start:
   ```bash
   docker compose up -d --build
   ```
3. Create your user (and optionally the demo data):
   ```bash
   docker compose exec kaizen kaizen user create yourname
   ```
4. Expose it to your tailnet over HTTPS (HTTPS is needed for secure cookies and for
   installing the app on your phone):
   ```bash
   tailscale serve --bg 8000
   ```
   Open `https://<machine>.<tailnet>.ts.net` and add it to your home screen.
5. Back up regularly. `kaizen backup` makes a consistent copy while the app runs:
   ```bash
   docker compose exec kaizen kaizen backup /data/backups/kaizen.db
   ```
   ```bash
   docker compose cp kaizen:/data/backups/kaizen.db ./kaizen-backup.db
   ```

The container runs as an unprivileged user on a read-only filesystem with all capabilities
dropped, and publishes the port on `127.0.0.1` only.

## Configuration

All settings are environment variables (or `.env`), prefixed `KAIZEN_`:

| Variable | Default | Notes |
|---|---|---|
| `KAIZEN_SECRET_KEY` | *(required)* | ≥ 32 chars. Peppers session-token hashes; rotating it signs everyone out. |
| `KAIZEN_TZ` | `UTC` | IANA time zone that defines "today". |
| `KAIZEN_DATABASE_URL` | `sqlite:///./data/kaizen.db` | Docker uses `/data/kaizen.db` on a volume. |
| `KAIZEN_ALLOWED_HOSTS` | `localhost,127.0.0.1,*.ts.net` | Host header allow-list (DNS-rebinding protection). |
| `KAIZEN_COOKIE_SECURE` | `true` | Keep `true`; works on localhost and behind `tailscale serve`. |
| `KAIZEN_SESSION_IDLE_DAYS` | `30` | Sign-out after this much inactivity. |
| `KAIZEN_SESSION_ABSOLUTE_DAYS` | `90` | Hard session lifetime. |
| `KAIZEN_HOST` / `KAIZEN_PORT` | `127.0.0.1` / `8000` | Used by `make run`. |

## How it's built

FastAPI · SQLModel on SQLite (WAL) · Alembic · Jinja2 + HTMX · Chart.js (vendored) ·
argon2 · pytest · ruff · uv. No Node build step, no CDNs, strict Content-Security-Policy.

```
app/
  core/        clock, errors, metric registry (no module imports)
  security/    users, server-side sessions, CSRF, headers, login throttle
  web/         templates, HUD macros, form helpers
  assistant/   command grammar (Phase 3: the AI assistant lives here)
  modules/
    health/    nutrition + training + body weight (self-contained, public api.py)
    planner/   tasks + goals (reads health numbers only via the metric registry)
    dashboard/ read-only HUD composition, briefing, live panels
  seed/        demo dataset
migrations/    Alembic
tests/
```

All business logic lives in plain service functions (`fn(session, user_id, input)`) with
typed inputs, so the web routes, the CLI and the future AI tools call the same code. See
[PLAN.md](PLAN.md) for the architecture and roadmap, [CONTRIBUTING.md](CONTRIBUTING.md) for the
conventions, and [SECURITY.md](SECURITY.md) for the threat model.
