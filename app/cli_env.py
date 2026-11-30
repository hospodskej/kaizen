"""Create a local .env with a fresh secret key (used by `make dev` on first run)."""

import secrets
from pathlib import Path


def main() -> None:
    env = Path(".env")
    if env.exists():
        print(".env already exists, leaving it alone.")
        return
    tz = "UTC"
    if Path("profile.toml").exists():
        from app.seed.profile import read_timezone

        tz = read_timezone(Path("profile.toml")) or tz
    env.write_text(
        f"KAIZEN_SECRET_KEY={secrets.token_urlsafe(48)}\n"
        "KAIZEN_ENV=dev\n"
        f"KAIZEN_TZ={tz}\n"
        "KAIZEN_DATABASE_URL=sqlite:///./data/kaizen.db\n"
    )
    env.chmod(0o600)
    print(f"Created .env with a fresh secret key (KAIZEN_TZ={tz}).")


if __name__ == "__main__":
    main()
