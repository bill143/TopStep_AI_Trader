# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: TopStep instrument catalog + decimal tick math (feature #10)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Decimal-precise tick math.

All price arithmetic uses ``decimal.Decimal``; no floats ever enter the path.
Rounding uses ``ROUND_HALF_AWAY_FROM_ZERO`` semantics so partial ticks do not
silently vanish. These helpers are pure functions - no I/O, no hidden state -
which means they compose cleanly inside order builders, backtests, and risk
clamps without threading concerns.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

_ZERO: Final[Decimal] = Decimal("0")


def _to_decimal(value: Decimal | int | str) -> Decimal:
    """Coerce integers or numeric strings to Decimal.

    Float inputs are refused: float->Decimal is a pit of rounding surprises
    at sub-penny tick sizes, so callers must pass Decimal or str.
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation as exc:
            raise ValueError(f"Cannot parse {value!r} as Decimal") from exc
    raise TypeError(
        f"Refusing to convert {type(value).__name__} to Decimal - "
        "pass Decimal or str to keep tick math precise."
    )


def round_to_tick(price: Decimal | int | str, tick_size: Decimal | int | str) -> Decimal:
    """Round ``price`` to the nearest multiple of ``tick_size``.

    Uses half-up rounding so 0.125 at tick 0.25 snaps up to 0.25, never 0.0.
    Raises ``ValueError`` if ``tick_size`` is not strictly positive.
    """
    px = _to_decimal(price)
    tick = _to_decimal(tick_size)
    if tick <= _ZERO:
        raise ValueError(f"tick_size must be > 0, got {tick}")
    # Integer number of ticks, then re-multiply.
    n_ticks = (px / tick).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return (n_ticks * tick).normalize()


def price_to_ticks(
    distance: Decimal | int | str, tick_size: Decimal | int | str
) -> int:
    """Convert a price distance to an integer tick count (signed).

    Rounds half-away-from-zero. Returns 0 only when the distance is exactly 0.
    """
    dist = _to_decimal(distance)
    tick = _to_decimal(tick_size)
    if tick <= _ZERO:
        raise ValueError(f"tick_size must be > 0, got {tick}")
    if dist == _ZERO:
        return 0
    n = (dist / tick).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(n)


def ticks_to_price(
    entry_price: Decimal | int | str,
    ticks: int,
    tick_size: Decimal | int | str,
    is_long: bool,
    is_stop: bool,
) -> Decimal:
    """Convert a tick offset back to an absolute price level.

    Convention (mirrors how brackets are placed in the wild):
      - Long stop  = entry - ticks*tick_size   (below entry)
      - Long target= entry + ticks*tick_size   (above entry)
      - Short stop = entry + ticks*tick_size   (above entry)
      - Short tgt  = entry - ticks*tick_size   (below entry)
    ``ticks`` must be >= 0; use the is_long/is_stop flags to control sign.
    """
    if ticks < 0:
        raise ValueError(f"ticks must be >= 0 (direction carried by flags), got {ticks}")
    entry = _to_decimal(entry_price)
    tick = _to_decimal(tick_size)
    if tick <= _ZERO:
        raise ValueError(f"tick_size must be > 0, got {tick}")
    delta = Decimal(ticks) * tick
    if is_long:
        return entry - delta if is_stop else entry + delta
    return entry + delta if is_stop else entry - delta


def dollars_to_ticks(
    dollars: Decimal | int | str,
    tick_value: Decimal | int | str,
) -> int:
    """Convert a dollar amount (e.g. risk budget) to a tick count.

    Rounds half-away-from-zero. ``tick_value`` must be > 0.
    """
    amt = _to_decimal(dollars)
    tv = _to_decimal(tick_value)
    if tv <= _ZERO:
        raise ValueError(f"tick_value must be > 0, got {tv}")
    if amt == _ZERO:
        return 0
    n = (amt / tv).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(n)


def ticks_to_dollars(ticks: int, tick_value: Decimal | int | str) -> Decimal:
    """Convert an integer tick count to a dollar amount (signed)."""
    tv = _to_decimal(tick_value)
    if tv <= _ZERO:
        raise ValueError(f"tick_value must be > 0, got {tv}")
    return Decimal(ticks) * tv


@dataclass(frozen=True)
class TickMath:
    """Instrument-bound facade so callers can avoid threading tick_size/value around.

    Create one per instrument:
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        stop_price = tm.stop_price(entry=Decimal("5000.00"), ticks=8, is_long=True)
    """

    tick_size: Decimal
    tick_value: Decimal

    def __post_init__(self) -> None:
        if self.tick_size <= _ZERO:
            raise ValueError(f"tick_size must be > 0, got {self.tick_size}")
        if self.tick_value <= _ZERO:
            raise ValueError(f"tick_value must be > 0, got {self.tick_value}")

    def round(self, price: Decimal | int | str) -> Decimal:
        return round_to_tick(price, self.tick_size)

    def ticks_between(
        self, from_price: Decimal | int | str, to_price: Decimal | int | str
    ) -> int:
        return price_to_ticks(_to_decimal(to_price) - _to_decimal(from_price), self.tick_size)

    def stop_price(
        self, entry: Decimal | int | str, ticks: int, is_long: bool
    ) -> Decimal:
        return ticks_to_price(entry, ticks, self.tick_size, is_long=is_long, is_stop=True)

    def target_price(
        self, entry: Decimal | int | str, ticks: int, is_long: bool
    ) -> Decimal:
        return ticks_to_price(entry, ticks, self.tick_size, is_long=is_long, is_stop=False)

    def risk_to_ticks(self, dollars: Decimal | int | str) -> int:
        return dollars_to_ticks(dollars, self.tick_value)

    def ticks_to_risk(self, ticks: int) -> Decimal:
        return ticks_to_dollars(ticks, self.tick_value)
