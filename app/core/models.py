"""Shared model helpers."""

from datetime import datetime

from sqlmodel import Field

from app.core import clock
from app.core.types import UTCDateTime


def created_at_field() -> datetime:
    return Field(default_factory=clock.now_utc, sa_type=UTCDateTime, nullable=False)


def updated_at_field() -> datetime:
    return Field(
        default_factory=clock.now_utc,
        sa_type=UTCDateTime,
        nullable=False,
        sa_column_kwargs={"onupdate": clock.now_utc},
    )


def utc_field(*, nullable: bool = False, index: bool = False):
    return Field(
        default=None if nullable else ...,
        sa_type=UTCDateTime,
        nullable=nullable,
        index=index,
    )
