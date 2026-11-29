"""Metric registry: lets one module expose numbers to another without importing it.

Example: the health module registers "health.body_weight"; the planner module reads it for
a linked goal by key only. Providers are plain functions over (session, user_id, ref).
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from sqlmodel import Session

Reader = Callable[[Session, int, int | None], float | None]
RefOptions = Callable[[Session, int], list[tuple[int, str]]]


@dataclass(frozen=True)
class MetricProvider:
    key: str
    label: str
    unit: str
    read: Reader
    ref_label: str | None = None  # e.g. "Exercise" when the metric needs a reference id
    ref_options: RefOptions | None = None
    higher_is_better: bool = True
    description: str = field(default="")

    @property
    def needs_ref(self) -> bool:
        return self.ref_options is not None


_registry: dict[str, MetricProvider] = {}


def register(provider: MetricProvider) -> None:
    _registry[provider.key] = provider


def get(key: str) -> MetricProvider | None:
    return _registry.get(key)


def all_providers() -> list[MetricProvider]:
    return sorted(_registry.values(), key=lambda p: p.label)
