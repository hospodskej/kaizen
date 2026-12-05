"""Entry point: `uv run kaizen-ml` or `python -m kaizen_ml`.

Host and port come from environment variables (same idea as the Go backend's config):
localhost by default, 0.0.0.0 inside Docker so other containers can reach it.
"""

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "kaizen_ml.app:app",
        host=os.environ.get("KAIZEN_ML_HOST", "127.0.0.1"),
        port=int(os.environ.get("KAIZEN_ML_PORT", "8001")),
    )


if __name__ == "__main__":  # true only when run as a program, not when imported
    main()
