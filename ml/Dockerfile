# ML service image. Build from the ml/ folder:  docker build -t kaizen-ml ml
FROM python:3.12-slim

# uv installs the exact versions pinned in uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.9.7 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app
# Dependencies first, code second: Docker caches the slow dependency layer, so code edits
# rebuild in seconds.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev && useradd --system --uid 10001 kaizen

USER kaizen
ENV PATH="/opt/venv/bin:$PATH" \
    KAIZEN_ML_HOST=0.0.0.0 \
    KAIZEN_ML_PORT=8001
EXPOSE 8001
CMD ["kaizen-ml"]
