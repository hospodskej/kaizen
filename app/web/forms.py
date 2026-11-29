"""Turn submitted HTML forms into validated Pydantic schemas."""

from collections.abc import Mapping
from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, ValidationError
from starlette.datastructures import FormData

from app.core import clock

FormErrors = dict[str, str]
IGNORED_FIELDS = {"csrf_token", "return_to", "next"}


def form_values(form: FormData | Mapping[str, Any]) -> dict[str, Any]:
    """Plain dict of submitted fields: trimmed strings, blanks become None."""
    out: dict[str, Any] = {}
    for key in form:
        if key in IGNORED_FIELDS:
            continue
        value = form.get(key)
        if isinstance(value, str):
            value = value.strip()
            out[key] = value if value != "" else None
    return out


def parse(schema: type[BaseModel], data: Mapping[str, Any]) -> tuple[BaseModel | None, FormErrors]:
    """Validate `data` against `schema`. Returns (model, {}) or (None, {field: message})."""
    try:
        return schema.model_validate({k: v for k, v in data.items() if v is not None}), {}
    except ValidationError as exc:
        errors: FormErrors = {}
        for err in exc.errors():
            field = str(err["loc"][0]) if err["loc"] else "__all__"
            msg = err["msg"].removeprefix("Value error, ")
            errors.setdefault(field, msg)
        return None, errors


def local_datetime(value: str | None) -> datetime | None:
    """Parse an <input type=datetime-local> value as local time → aware UTC datetime."""
    if not value:
        return None
    try:
        naive = datetime.fromisoformat(value)
    except ValueError:
        return None
    return clock.local_to_utc(naive.date(), naive.time())


def local_input_value(dt: datetime | None) -> str:
    """Format an aware datetime for a datetime-local input (local time, minutes)."""
    if dt is None:
        return ""
    return clock.to_local(dt).strftime("%Y-%m-%dT%H:%M")


def parse_date(value: str | None, default: date | None = None) -> date | None:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError:
        return default


def default_time_for(day: date, at: time = time(12, 0)) -> datetime:
    """'Now' if day is today, else a sensible time on that local day."""
    if day == clock.today():
        return clock.now_utc()
    return clock.local_to_utc(day, at)
