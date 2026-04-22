# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G7 - EOD flat worker (per-symbol schedule)
# Source: policy driven by TopStep + session-close rules per instrument
# Author: TopStep AI Trader project - Date: 2026-04-21

"""End-of-day flat-all worker.

Per-symbol async worker that (a) cancels working orders and (b) flattens
open positions ``lead_minutes`` before the symbol's session close, then
emits a compliance event. One worker covers all configured symbols.

Scheduling is time-based rather than tick-based on purpose - the worker
must fire even if the market is thin and no bars are printing.

The broker interface is a ``Protocol``; tests inject a fake.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger(__name__)


class EodFlatBroker(Protocol):
    """Minimal broker surface the EOD worker needs."""

    async def cancel_all_working(self, symbol: str) -> int:
        """Cancel every working order for ``symbol``. Returns number cancelled."""
        ...

    async def flatten_symbol(self, symbol: str) -> int:
        """Flatten all positions in ``symbol``. Returns number flattened."""
        ...


class SymbolCloseSchedule(BaseModel):
    """Session-close configuration for one symbol."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    close_time_utc: time  # daily close time in UTC
    lead_minutes: int = Field(ge=0, le=120)
    weekdays: tuple[int, ...] = Field(default=(0, 1, 2, 3, 4))  # Mon-Fri


@dataclass(frozen=True)
class EodFlatEvent:
    """Event emitted after an EOD flatten attempt."""

    symbol: str
    orders_cancelled: int
    positions_flattened: int
    fired_at_utc: datetime
    close_time_utc: datetime


class EodFlatWorker:
    """Async worker enforcing per-symbol EOD flattens."""

    def __init__(
        self,
        broker: EodFlatBroker,
        schedules: Iterable[SymbolCloseSchedule],
        sink: Callable[[EodFlatEvent], None] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._broker = broker
        self._schedules = list(schedules)
        self._sink = sink
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    def _next_fire_time(self, schedule: SymbolCloseSchedule, now: datetime) -> datetime:
        """Next UTC datetime the worker should fire for this schedule."""
        # Anchor at today's close; roll forward if already past.
        today_close = datetime.combine(now.date(), schedule.close_time_utc, tzinfo=timezone.utc)
        fire_today = today_close - timedelta(minutes=schedule.lead_minutes)

        candidate = fire_today
        # Walk forward day-by-day until we hit an allowed weekday strictly in the future.
        d: date = candidate.date()
        while True:
            candidate = datetime.combine(d, schedule.close_time_utc, tzinfo=timezone.utc) - timedelta(
                minutes=schedule.lead_minutes
            )
            if candidate > now and candidate.weekday() in schedule.weekdays:
                return candidate
            d = d + timedelta(days=1)

    async def _fire(self, schedule: SymbolCloseSchedule, at: datetime) -> EodFlatEvent:
        try:
            cancelled = await self._broker.cancel_all_working(schedule.symbol)
        except Exception:
            log.exception("cancel_all_working failed for %s", schedule.symbol)
            cancelled = 0
        try:
            flattened = await self._broker.flatten_symbol(schedule.symbol)
        except Exception:
            log.exception("flatten_symbol failed for %s", schedule.symbol)
            flattened = 0
        close_dt = datetime.combine(at.date(), schedule.close_time_utc, tzinfo=timezone.utc)
        event = EodFlatEvent(
            symbol=schedule.symbol,
            orders_cancelled=cancelled,
            positions_flattened=flattened,
            fired_at_utc=at,
            close_time_utc=close_dt,
        )
        if self._sink is not None:
            try:
                self._sink(event)
            except Exception:
                log.exception("EOD sink raised")
        return event

    async def fire_once(self) -> list[EodFlatEvent]:
        """One-shot helper: fire every schedule that is *currently* inside its window.

        Useful both in tests and as the initial catch-up pass on process boot.
        """
        now = self._clock()
        events: list[EodFlatEvent] = []
        for schedule in self._schedules:
            today_close = datetime.combine(
                now.date(), schedule.close_time_utc, tzinfo=timezone.utc
            )
            window_open = today_close - timedelta(minutes=schedule.lead_minutes)
            if window_open <= now <= today_close and now.weekday() in schedule.weekdays:
                events.append(await self._fire(schedule, now))
        return events

    async def start(self) -> None:
        if self._task is not None:
            raise RuntimeError("worker already started")
        self._stop.clear()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while not self._stop.is_set():
            now = self._clock()
            if not self._schedules:
                return
            targets = [
                (s, self._next_fire_time(s, now)) for s in self._schedules
            ]
            targets.sort(key=lambda p: p[1])
            schedule, when = targets[0]
            wait = (when - now).total_seconds()
            if wait > 0:
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=wait)
                    return  # stop requested
                except asyncio.TimeoutError:
                    pass
            await self._fire(schedule, self._clock())


def load_close_schedule(path: str | Path) -> tuple[SymbolCloseSchedule, ...]:
    """Parse the session-close YAML."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Close schedule YAML not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    records = raw.get("schedules", [])
    return tuple(SymbolCloseSchedule.model_validate(r) for r in records)
