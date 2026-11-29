"""Create a local .env with a fresh secret key (used by `make dev` on first run)."""

import secrets
from pathlib import Path


def main() -> None:
    env = Path(".env")
    if env.exists():
        print(".env already exists, leaving it alone.")
        return
    env.write_text(
        f"KAIZEN_SECRET_KEY={secrets.token_urlsafe(48)}\n"
        "KAIZEN_ENV=dev\n"
        "KAIZEN_TZ=UTC\n"
        "KAIZEN_DATABASE_URL=sqlite:///./data/kaizen.db\n"
    )
    env.chmod(0o600)
    print("Created .env with a fresh secret key. Set KAIZEN_TZ to your time zone.")


if __name__ == "__main__":
    main()
