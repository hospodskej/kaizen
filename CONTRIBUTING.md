# Kaizen: project conventions

Self-hosted personal HUD (nutrition, training, goals, deadlines). Single user, reached over
Tailscale. See PLAN.md for architecture and roadmap, SECURITY.md for the threat model.

## Commands

- `make dev`: one-command local run (sync deps, create .env, migrate, seed, serve on 127.0.0.1:8000)
- `make test` / `make lint` / `make fmt` / `make check`
- `uv run alembic revision --autogenerate -m "<what>"`: after any model change
- `uv run kaizen --help`: admin CLI (`init`, `user create|passwd`, `profile apply`, `demo`, `backup`)
- `profile.toml` is personal health data: it is git-ignored and must never be committed.
- Reset a dev database: delete `data/kaizen.db*`, then `make migrate seed`

Always run `make check` before committing. Tests and ruff must be green.

## Architecture rules

1. **Business logic lives only in services** (`app/modules/<mod>/services/*.py`): plain
   functions `fn(session: Session, user_id: int, ...) -> ...`. No FastAPI, Request, templates
   or HTTP concepts inside services. Inputs are Pydantic schemas (`schemas.py`) with bounds;
   these schemas will become AI tool definitions, so give fields clear names and descriptions.
2. **Routes are thin**: auth → parse/validate form into a schema → call one service →
   render or redirect. No queries in routes or templates.
3. **Services raise `app.core.errors.DomainError` / `NotFound`** for expected failures.
   Messages must be user-presentable. Routes turn them into flashes / 4xx.
4. **Module boundaries**:
   - `app/core`, `app/security`, `app/web` never import from `app/modules`.
   - `health` is self-contained: imports only `app.core` (+ `app.web`/`app.security` in routes).
   - Other modules use `health` only through `app/modules/health/api.py`.
   - `planner` never imports `health`; it reads numbers via `app.core.metrics` registry keys.
   - `dashboard` is read-only and composes public `api.py` facades into view models.
5. **Every owned table has `user_id`** and every query filters on it.
6. **Tables are prefixed by module**: `health_*`, `planner_*`. Shared: `users`, `auth_sessions`.
7. **Time**: store UTC via `UTCDateTime` columns; use `app.core.clock` for "now", "today" and
   local day bounds. Never call `datetime.now()` directly. Dates (no time) are local dates.
8. **No raw SQL strings.** Use SQLModel/SQLAlchemy expressions.
9. New tables: add the model, import it in `app/models.py`, autogenerate a migration, review
   it, and keep `tests/test_migrations.py` green.
10. **Wiring lives in `app/bootstrap.py`** (clock, secret pepper, metric providers). The web
    app and the CLI both call `bootstrap.setup()`; the Phase 3 AI runner must too.
11. **Cross-module numbers go through `app.core.metrics`.** To expose a new metric, add a
    provider in the owning module's `metrics.py` and register it in `bootstrap`.
12. **The assistant layer** (`app/assistant/`) only calls module `api.py` facades. Phase 1 is
    a deterministic grammar (`commands.py`); Phase 3 adds LLM tool use next to it. Tools
    must map 1:1 onto service functions and their Pydantic input schemas.
13. Demo data (`app/seed/demo.py`) goes through services. Wrap clock changes in
    `clock.preserved()`; never call `clock.freeze(None)` from app code.

## Web / frontend

- Server-rendered Jinja2 + HTMX. No Node build step. Vendored libs in `app/static/vendor/`.
- **Strict CSP**: no inline `<script>`, no inline `style=""`, no `hx-on`, no eval. Wire JS in
  `app/static/js/app.js`; pass data via `<script type="application/json">` blocks; draw
  proportions with SVG attributes (see `_hud.html` macros).
- Every form includes `<input type="hidden" name="csrf_token" value="{{ csrf_token(request) }}">`;
  HTMX requests send `X-CSRF-Token` automatically via `hx-headers` on `<body>`.
- Reuse macros from `app/web/templates/_hud.html` and design tokens from `app/static/css/app.css`.
  Mobile-first; touch targets ≥ 48px; numbers in the mono font.
- Templates live in `app/modules/<mod>/templates/<mod>/`, shared ones in `app/web/templates/`.
- Import form macros **with context**: `{% from "_forms.html" import csrf, field with context %}`.
- `/` is the minimal home (neural core in `data-mode="hero"`, readouts, briefing, command bar);
  keep it minimal. Detailed panels live on `/overview`. Home must fit one screen at 1366×768+.
- HUD panels are independently refreshable: `dashboard/read.py:PANELS` + `/hud/panel/<name>`.
  A write that should refresh the HUD sends `HX-Trigger: kaizen:data-changed`.
- Don't put `id=` on elements whose attributes JS changes at runtime (e.g. Chart.js canvases):
  HTMX copies attributes between same-id elements on swap, which trips the CSP. Use
  `data-*` hooks instead.
- Colour semantics: azure = normal/primary, amber (`--warn`) = due soon / slightly over,
  red (`--bad`) = overdue / well over, green (`--ok`) = on target / done.

## Testing

- `tests/conftest.py` gives `app`, `client` (HTTPS test client), `session`, `user`,
  `auth_client` (logged in) and `csrf` (that session's token).
- Service tests call services directly with a session; route tests go through the client.
- Freeze time with `clock.freeze(dt)`; the `app` fixture resets it.

## Style

- Python 3.12, type hints everywhere, ruff (line length 100).
- Small focused commits with imperative messages ("Add meal logging service").
- Visual changes: check phone (390 px), tablet (768 px), laptop (1440 px) and wall
  (1920×1080, must fit one screen) with Playwright screenshots before committing.
- Keep docs (README, SECURITY.md, PLAN.md) in sync when behaviour changes.
- No tool, assistant or generator attribution anywhere in the repo, commits or PRs.
