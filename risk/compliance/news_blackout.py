# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G5 - News blackout windows
# Source: policy driven by TopStep + operator risk tolerance
# Author: TopStep AI Trader project - Date: 2026-04-21

"""High-impact-news blackout.

Blocks **new** entries within ``pre_minutes`` before and ``post_minutes``
after configured economic events. Existing positions are intentionally
NOT auto-flattened - the operator decides whether to carry through the
release.

Events live in a YAML file; a runtime injection surface is provided so
the app can pull from an economic-calendar API at boot.
"""

from __future__ import annotations

from bisect import insort
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

Severity = Literal["high", "medium"]
EventKind = Literal["FOMC", "CPI", "NFP", "GDP", "PPI", "PCE", "ISM", "OTHER"]


class NewsEvent(BaseModel):
    """One scheduled high-impact news event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EventKind
    severity: Severity
    name: str
    when_utc: datetime
    pre_minutes: int = Field(ge=0, le=240)
    post_minutes: int = Field(ge=0, le=240)
    symbols: tuple[str, ...] = ()  # empty = applies to all symbols

    @field_validator("when_utc")
    @classmethod
    def _tz_aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("when_utc must be timezone-aware")
        return v.astimezone(timezone.utc)


@dataclass(frozen=True)
class BlackoutHit:
    """Returned when an evaluation finds the symbol is currently blacked out."""

    event: NewsEvent
    window_start: datetime
    window_end: datetime


class NewsBlackoutService:
    """Window-based pre-trade check."""

    def __init__(self, events: Iterable[NewsEvent] = ()) -> None:
        self._events: list[NewsEvent] = []
        for e in events:
            self.add_event(e)

    def add_event(self, event: NewsEvent) -> None:
        insort(self._events, event, key=lambda e: e.when_utc)

    def replace_events(self, events: Iterable[NewsEvent]) -> None:
        self._events = sorted(list(events), key=lambda e: e.when_utc)

    @property
    def events(self) -> tuple[NewsEvent, ...]:
        return tuple(self._events)

    def _applies_to(self, event: NewsEvent, symbol: str) -> bool:
        return not event.symbols or symbol in event.symbols

    def check(self, symbol: str, now_utc: datetime) -> BlackoutHit | None:
        """Return the earliest blackout window that contains ``now_utc`` for ``symbol``.

        ``None`` means clear to enter.
        """
        if now_utc.tzinfo is None:
            raise ValueError("now_utc must be timezone-aware")
        now_utc = now_utc.astimezone(timezone.utc)
        for e in self._events:
            start = e.when_utc - timedelta(minutes=e.pre_minutes)
            end = e.when_utc + timedelta(minutes=e.post_minutes)
            if now_utc < start:
                # Events are sorted - no earlier event can still match.
                continue
            if now_utc <= end and self._applies_to(e, symbol):
                return BlackoutHit(event=e, window_start=start, window_end=end)
        return None

    def is_blocked(self, symbol: str, now_utc: datetime) -> bool:
        return self.check(symbol, now_utc) is not None


def load_news_events(path: str | Path) -> tuple[NewsEvent, ...]:
    """Load events from a YAML file with schema::

        events:
          - kind: FOMC
            severity: high
            name: FOMC rate decision
            when_utc: "2026-05-01T18:00:00Z"
            pre_minutes: 15
            post_minutes: 30
            symbols: []        # or ["MES", "MNQ"]
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"News events YAML not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    records = raw.get("events", [])
    return tuple(NewsEvent.model_validate(r) for r in records)
