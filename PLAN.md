# Kaizen — Phase 1 Plan

> **Status:** Phase 1 is complete (milestones 1–7). Changes made during the build: an
> assistant-centric HUD with a command bar (deterministic grammar now, AI in Phase 3), an
> electric-azure palette, independently refreshable HUD panels (a head start on Phase 4),
> and a `kaizen backup` command. Later: a body profile with suggested targets and body
> composition, and a minimal home page where the neural core is the page (all panels at
> `/overview`).

A self-hosted personal HUD: nutrition, training, goals and deadlines in one place.
Phase 1 = core + dashboard with manual entry. Phases 2–4 (calendar sync, AI assistant,
voice/kiosk) must plug in without rewrites.

## Decisions from Q&A

| Topic | Decision |
|---|---|
| Goal values | **Hybrid** – a goal is either manual or linked to a metric source (lift e1RM, top set, body weight, 7-day avg protein/kcal). Linked goals update themselves. |
| Meal logging | **Seed food library** of ~150 common foods (macros per 100 g). Search is ranked by how often you log a food (a query, no extra table). No saved combos/barcodes in Phase 1. |
| Workouts | **Routines** – templates (e.g. Push/Pull/Legs). Starting a session pre-lists exercises with last session's numbers to beat. Ad-hoc sessions still allowed. |
| Targets | **Single, dated** – one active set of targets; changing them adds a row with `effective_from`, so history is judged against the targets of that day. |

## Architecture

```
            ┌──────────── HTTP (Jinja2 + HTMX) ────────────┐   Phase 3: AI tool adapters
 browser ──▶│ routes (thin): parse form → schema → service │◀── (LLM tool use) call the  
            └───────────────────────┬──────────────────────┘    same service functions
                                    ▼
            ┌──────────── service layer (plain Python) ─────────────┐
            │  health.services   planner.services   dashboard.read  │
            └───────────────────────┬───────────────────────────────┘
                                    ▼
                 SQLModel models ── SQLite (WAL) ── Alembic
```

Principles:

1. **All business logic lives in services**: plain functions
   `fn(session: Session, user_id: int, data: SomeInput) -> SomeOutput`.
   No FastAPI/Request objects inside services. Inputs are Pydantic models → their JSON
   schemas become AI tool definitions in Phase 3 for free.
2. **Routes are thin**: auth + CSRF + form parsing + calling one service + rendering.
3. **Modules with hard boundaries** (`app/modules/<name>/`), each owning its models, services,
   routes, templates, migrations-tagged tables (`health_*`, `planner_*`).
   - `health` (nutrition + training + body weight) is **self-contained**: it imports only
     `app.core`, never another module. Other modules use only `app.modules.health.api`
     (its public facade). This is what makes a later split into its own multi-user app clean.
   - `planner` (goals + tasks) never imports `health`. Linked goals read values through a
     **metric registry** in `app.core.metrics`: `health` registers providers
     (`"health.lift_e1rm"`, `"health.body_weight"`, …); `planner` looks them up by key.
   - `dashboard` is a read-only composer over the public facades.
4. **Every owned row has `user_id`** and every service takes `user_id`, even though there is
   one user. Cheap now; makes multi-user split and AI tool scoping trivial later.
5. **Time**: timestamps stored as UTC; "today" and day boundaries computed in `KAIZEN_TZ`.
   A single `core.clock` module so tests can freeze time.

### How later phases plug in

| Phase | Hook already in Phase 1 |
|---|---|
| 2 – Google Calendar | `planner_tasks.external_source` + `external_id` columns; `planner.services.upsert_external_task()`; a `app/integrations/` package slot. Sync job = a CLI command/cron calling services. |
| 3 – AI assistant | Services have typed Pydantic inputs/outputs and no web coupling; an `app/assistant/tools.py` will map tool names → service functions. Domain errors (`NotFound`, `DomainError`) are plain exceptions with messages suitable for a model. |
| 4 – Voice / wall kiosk | Dashboard is made of independent HUD panels, each its own partial endpoint (`/hud/panel/<name>`) that can self-refresh via `hx-trigger="every Ns"`. Server-side sessions table supports labelled long-lived device sessions (revocable) for a wall screen. Layout already scales to ≥1920 px. |

## Stack

Python 3.12 · FastAPI · SQLModel (SQLite, WAL mode) · Alembic · Jinja2 · HTMX 2 ·
Chart.js 4 (both vendored in `static/vendor/`) · argon2-cffi · pydantic-settings ·
pytest · ruff · uv (lockfile) · Docker Compose.
No Alpine.js unless a real need appears (keeps a strict CSP possible: no inline scripts, no eval).

## Data model

Common columns on owned tables: `id`, `user_id` (FK users), `created_at`, `updated_at`.

**Core / auth**
- `users`: username (unique), password_hash (argon2id)
- `auth_sessions`: token_hash (sha256 of cookie token, unique), user_id, csrf_token,
  created_at, last_seen_at, expires_at, user_agent, label (e.g. "wall display")

**health – nutrition**
- `health_foods`: user_id (NULL = shared library item), name, brand?, kcal_100g,
  protein_100g, carbs_100g, fat_100g, default_serving_g?, archived
- `health_meal_entries`: food_id, grams, meal_type (breakfast/lunch/dinner/snack),
  eaten_at (UTC), note?, **snapshot** kcal/protein_g/carbs_g/fat_g (so editing a food never
  rewrites history)
- `health_nutrition_targets`: effective_from (date), kcal, protein_g, carbs_g, fat_g
  — target for day D = latest row with `effective_from <= D`

**health – training**
- `health_exercises`: name, muscle_group, is_key_lift, archived
- `health_routines`: name, notes, position
- `health_routine_items`: routine_id, exercise_id, position, target_sets, rep_min, rep_max
- `health_workout_sessions`: routine_id?, started_at, ended_at?, notes
- `health_sets`: session_id, exercise_id, set_index, weight_kg, reps, rpe? (1–10, step 0.5),
  is_warmup
- `health_body_weights`: measured_at, weight_kg (trend = daily last value + 7-day moving avg)

**planner**
- `planner_goals`: title, unit (e.g. "kg"), start_value, target_value, current_value
  (manual goals), deadline?, status (active/achieved/paused/abandoned),
  source (`manual` or a registry key), source_ref? (e.g. exercise id).
  Direction (up/down) is derived from start vs target; progress = clamp((cur−start)/(target−start)).
- `planner_tasks`: title, due_date, due_time?, category (work/uni/personal), done, done_at?,
  notes?, external_source?, external_id? (unique together)

Derived (computed in services, not stored): daily macro totals, e1RM (Epley,
reps ≤ 12), key-lift progress series, deadline buckets (overdue / today / next 7 days).

## Pages

- `/` **HUD** – panels: Today's fuel (kcal + 3 macro gauges vs target), Last workout +
  key-lift e1RM sparklines, Deadlines next 7 days (overdue flagged), Goals progress,
  Body-weight trend (Chart.js line + 7-day avg).
- `/log` **Quick log** – one screen with big tap targets: meal / set / weight / task.
  Meal: type-ahead food search → grams (prefilled with default serving) → meal type
  auto-picked by time of day → one tap. Set: active session shows the next exercise,
  last time's weight×reps prefilled, "+ set" in one tap.
- `/nutrition` (day view, entries, targets), `/nutrition/foods` (list/edit)
- `/training` (sessions), `/training/session/<id>` (live logging), `/training/exercises`,
  `/training/routines`, `/training/weight`
- `/goals`, `/tasks` – list + edit + quick toggle
- `/login`, `/logout`

Design direction (revised): **assistant-centric**. The HUD is built around an animated
assistant core: a glowing azure orb of rotating tick rings, fragmented light streaks and a
slowly turning 3D neural mesh whose synapses fire signals (canvas, paused when hidden,
static under reduced-motion). Next to it the assistant **briefs** you in plain language
(greeting, overdue/today deadlines, fuel left, new bests) and offers a **command bar**.
In Phase 1 the bar understands a small deterministic grammar (`200g chicken`,
`weight 82.4`, `task Call mum fri`); in Phase 3 the same bar routes to the AI assistant.
Data panels (fuel, training, deadlines, goals, mass) orbit the core: translucent holographic
panels, electric azure signal colour, violet ionisation accents, amber for warnings, green on target, red overdue. Every metric
shows its **Δ** (kaizen = continuous improvement). Phone: core + briefing on top, panels
below. Laptop: core in the centre column. Wall (≥1800 px): four columns, fits 1080p.

## Security (summary — full version in SECURITY.md)

- Single user; argon2id hashes; user created via CLI (`kaizen user create`), never via web.
- Server-side sessions: random 256-bit token in an `HttpOnly; SameSite=Lax; Secure` cookie,
  only its SHA-256 stored; idle + absolute expiry; logout revokes.
- CSRF: per-session synchronizer token, required on every non-GET (form field or
  `X-CSRF-Token` header set by HTMX); plus Origin check. Login form uses a double-submit token.
- Login throttling (in-memory, per IP + global backoff).
- Strict security headers: CSP (`script-src 'self'`, no inline/eval), `frame-ancestors 'none'`,
  `nosniff`, `Referrer-Policy`, etc.
- Binds to `127.0.0.1` by default (Docker publishes `127.0.0.1:8000`); reach via
  `tailscale serve` (gives HTTPS, which PWAs and Secure cookies need).
- All input validated by Pydantic schemas with bounds; ORM only, no SQL string building.
- Secrets in `.env` (git-ignored); `.env.example` committed.

## Folder structure

```
kaizen/
├── app/
│   ├── main.py              # app factory, middleware, router mounting
│   ├── config.py            # pydantic-settings (KAIZEN_* env)
│   ├── db.py                # engine (WAL, FK on), session dependency
│   ├── cli.py               # `kaizen` CLI: user create/passwd, seed foods/demo, …
│   ├── core/                # clock, errors, metrics registry, shared schema helpers
│   ├── security/            # passwords, sessions, csrf, headers, rate limit, auth routes
│   ├── web/                 # template env, shared templates, flash/htmx helpers
│   ├── modules/
│   │   ├── health/
│   │   │   ├── models.py  schemas.py  api.py (public facade)  metrics.py
│   │   │   ├── services/  nutrition.py  training.py  body.py
│   │   │   ├── routes/    nutrition.py  training.py
│   │   │   ├── templates/health/…
│   │   │   └── data/foods.csv          # seed library
│   │   ├── planner/  (models, schemas, api, services, routes, templates)
│   │   └── dashboard/ (read.py, routes.py, templates)
│   ├── seed/demo.py         # realistic 6-week demo dataset
│   └── static/  css/ js/ fonts/ icons/ vendor/(htmx, chart.js)  manifest + sw.js
├── migrations/              # Alembic
├── tests/                   # unit (services) + integration (routes, auth, csrf, migrations)
├── Dockerfile  compose.yaml  Makefile  pyproject.toml  uv.lock
├── .env.example  README.md  SECURITY.md  CONTRIBUTING.md  PLAN.md
```

## Running

- Local, one command: `make dev` → creates venv (uv), writes `.env` with a fresh secret if
  missing, runs migrations, seeds food library + demo data on an empty DB, prompts for a
  password once if no user exists, starts on `http://127.0.0.1:8000`.
- Docker: `docker compose up -d` (migrations run on start; DB in a named volume).
- Quality: `make test`, `make lint` (ruff check + format check).

## Milestones (each: tests + ruff green → commit → push → 2–3 line summary)

1. **Skeleton** – tooling, config, DB + Alembic, app factory, base layout + design tokens,
   health endpoint, CONTRIBUTING.md, Docker skeleton.
2. **Auth & security** – users, sessions, login/logout, CSRF, headers, throttling, CLI,
   SECURITY.md.
3. **Nutrition** – foods + library seed, meal log, dated targets, day view, quick meal entry.
4. **Training** – exercises, routines, sessions, sets, body weight, quick set entry.
5. **Planner** – tasks with deadline buckets; goals with metric registry (manual + linked).
6. **HUD dashboard** – panels, Chart.js charts, Δ indicators, demo seed data.
7. **PWA + polish** – manifest, icons, service worker, offline page, responsive/wall pass,
   README, final review and Phase 2 hand-off notes.

## Out of scope for Phase 1

Calendar sync, AI chat, voice, kiosk mode, barcode lookup, saved meal combos,
multi-user UI, notifications, data export (could be added cheaply if you want it).
