"""Realistic demo dataset so the HUD looks alive on a fresh install (filled in later)."""

from sqlmodel import Session


def load_demo_if_empty(session: Session) -> str | None:
    return None
