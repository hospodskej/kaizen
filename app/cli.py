"""`kaizen` command-line interface (argparse, no extra dependencies)."""

import argparse
import sys

from sqlmodel import Session

from app.config import get_settings
from app.core import clock
from app.db import make_engine


def _session() -> Session:
    settings = get_settings()
    clock.configure(settings.tz)
    return Session(make_engine(settings.database_url))


def cmd_init(args: argparse.Namespace) -> int:
    """Idempotent first-run setup. Extended by later milestones (food library, demo data)."""
    with _session():
        pass
    print("init: nothing to do yet")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kaizen", description="Kaizen administration")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="first-run setup (safe to run repeatedly)")
    p_init.add_argument(
        "--demo-if-empty", action="store_true", help="load demo data into an empty database"
    )
    p_init.set_defaults(func=cmd_init)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
