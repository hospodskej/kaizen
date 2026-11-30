"""`kaizen` command-line interface (argparse, no extra dependencies)."""

import argparse
import getpass
import os
import sys

from sqlmodel import Session

from app import bootstrap
from app.config import get_settings
from app.core.errors import DomainError
from app.db import make_engine
from app.security import service as auth
from app.security.passwords import MIN_PASSWORD_LENGTH


def _session() -> Session:
    settings = get_settings()
    bootstrap.setup(settings)
    return Session(make_engine(settings.database_url))


def _ask_password() -> str:
    env_pw = os.environ.get("KAIZEN_NEW_PASSWORD")
    if env_pw:
        return env_pw
    while True:
        pw = getpass.getpass(f"Password (min {MIN_PASSWORD_LENGTH} chars): ")
        if len(pw) < MIN_PASSWORD_LENGTH:
            print("Too short.")
            continue
        if pw != getpass.getpass("Repeat: "):
            print("Passwords differ.")
            continue
        return pw


def cmd_user_create(args: argparse.Namespace) -> int:
    with _session() as db:
        try:
            user = auth.create_user(db, args.username, _ask_password())
        except (DomainError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    print(f"Created user {user.username!r}.")
    return 0


def cmd_user_passwd(args: argparse.Namespace) -> int:
    with _session() as db:
        try:
            auth.set_password(db, args.username, _ask_password())
        except (DomainError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    print("Password changed; all devices were signed out.")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    """Idempotent first-run setup: food library, optional demo data, first user."""
    from app.modules.health.seed import seed_food_library

    with _session() as db:
        added = seed_food_library(db)
        if added:
            print(f"Food library: added {added} foods.")
        if auth.count_users(db) == 0:
            if sys.stdin.isatty() or os.environ.get("KAIZEN_NEW_PASSWORD"):
                username = os.environ.get("KAIZEN_NEW_USERNAME") or input("Create user. Username: ")
                try:
                    auth.create_user(db, username, _ask_password())
                except (DomainError, ValueError) as exc:
                    print(f"error: {exc}", file=sys.stderr)
                    return 1
                print(f"Created user {username.strip().lower()!r}.")
            else:
                print("No user yet. Create one with: kaizen user create <username>")
                return 0
        if args.demo_if_empty:
            from app.seed.demo import load_demo_if_empty

            msg = load_demo_if_empty(db)
            if msg:
                print(msg)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Load the demo dataset into a user (default: the first one) that has no data."""
    from sqlmodel import col, select

    from app.modules.health.seed import seed_food_library
    from app.security.models import User
    from app.seed.demo import _has_data, load_demo

    with _session() as db:
        seed_food_library(db)
        stmt = select(User).order_by(col(User.id))
        if args.username:
            stmt = stmt.where(User.username == args.username.lower())
        user = db.exec(stmt).first()
        if user is None:
            print(
                "error: no such user; create one with: kaizen user create <name>", file=sys.stderr
            )
            return 1
        if _has_data(db, user.id):  # type: ignore[arg-type]
            print(f"User {user.username!r} already has data; not loading the demo.")
            return 1
        print(load_demo(db, user))
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    """Consistent online copy of the SQLite database (safe while the app is running)."""
    import sqlite3
    from datetime import datetime
    from pathlib import Path

    url = get_settings().database_url
    if not url.startswith("sqlite:///"):
        print("error: backup supports SQLite databases only", file=sys.stderr)
        return 1
    src_path = Path(url.removeprefix("sqlite:///"))
    if args.path:
        dest = Path(args.path)
    else:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = src_path.parent / "backups" / f"kaizen-{stamp}.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    dest.chmod(0o600)
    print(f"Backed up to {dest}")
    return 0


def cmd_profile_apply(args: argparse.Namespace) -> int:
    """Create/update an account from a profile file (instead of demo data)."""
    from pathlib import Path

    from app.modules.health.seed import seed_food_library
    from app.seed.profile import apply, load_file

    path = Path(args.file)
    if not path.exists():
        print(f"error: {path} not found (copy profile.example.toml to start)", file=sys.stderr)
        return 1
    settings = get_settings()
    with _session() as db:
        try:
            spec = load_file(path)
        except DomainError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        seed_food_library(db)
        user = auth.get_user_by_username(db, spec.account.username)
        if user is None:
            print(f"Creating user {spec.account.username.lower()!r}.")
            try:
                user = auth.create_user(db, spec.account.username, _ask_password())
            except (DomainError, ValueError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
        try:
            for line in apply(db, user, spec):
                print("  " + line)
        except DomainError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
            return 1
        username = user.username
    tz = spec.account.timezone
    if tz and tz != settings.tz:
        print(f"note: set KAIZEN_TZ={tz} in .env (currently {settings.tz}) and restart.")
    print(f"Profile applied to {username!r}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kaizen", description="Kaizen administration")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="first-run setup (safe to run repeatedly)")
    p_init.add_argument(
        "--demo-if-empty", action="store_true", help="load demo data into an empty database"
    )
    p_init.set_defaults(func=cmd_init)

    p_demo = sub.add_parser("demo", help="load realistic demo data into an empty account")
    p_demo.add_argument("username", nargs="?", help="defaults to the first user")
    p_demo.set_defaults(func=cmd_demo)

    p_profile = sub.add_parser("profile", help="set up an account from a profile file")
    profile_sub = p_profile.add_subparsers(dest="profile_command", required=True)
    p_apply = profile_sub.add_parser("apply", help="apply profile.toml (safe to re-run)")
    p_apply.add_argument("file", nargs="?", default="profile.toml")
    p_apply.set_defaults(func=cmd_profile_apply)

    p_backup = sub.add_parser("backup", help="copy the database to a backup file")
    p_backup.add_argument("path", nargs="?", help="default: <db dir>/backups/kaizen-<time>.db")
    p_backup.set_defaults(func=cmd_backup)

    p_user = sub.add_parser("user", help="manage the login user")
    user_sub = p_user.add_subparsers(dest="user_command", required=True)
    p_create = user_sub.add_parser("create", help="create a user (prompts for password)")
    p_create.add_argument("username")
    p_create.set_defaults(func=cmd_user_create)
    p_pw = user_sub.add_parser("passwd", help="change password and sign out all devices")
    p_pw.add_argument("username")
    p_pw.set_defaults(func=cmd_user_passwd)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
