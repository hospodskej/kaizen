# ml: Python AI/ML service

Models and analysis the backend asks for. Internal only: never exposed to browsers or
devices. Built with FastAPI; dependencies managed by [uv](https://docs.astral.sh/uv/).

```bash
uv sync                    # once: creates .venv with the locked versions
uv run kaizen-ml           # http://127.0.0.1:8001
uv run pytest              # tests
uv run ruff check .        # lint (ruff check --fix . to fix)
uv run ruff format .       # format
uv add <package>           # add a dependency (updates pyproject.toml and uv.lock)
```

Settings: `KAIZEN_ML_HOST` (default `127.0.0.1`), `KAIZEN_ML_PORT` (default `8001`).

## Layout

```
src/kaizen_ml/
  __init__.py    package marker + version
  __main__.py    entry point (starts the server)
  app.py         HTTP endpoints, matching ../api/http/ml.yaml
tests/           pytest tests
```

New capabilities get their own module or subpackage (e.g. `kaizen_ml/forecast/`) with the
model code free of HTTP, and a thin endpoint in `app.py`.
