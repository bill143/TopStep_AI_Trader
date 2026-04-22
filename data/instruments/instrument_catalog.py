# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: TopStep instrument catalog + decimal tick math (feature #10)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Pydantic-validated instrument catalog loaded from YAML.

Every numeric field is stored as ``Decimal`` to keep tick math exact.
The catalog is immutable after load; hot-reload is a Step-2 concern.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from data.instruments.decimal_tick_math import TickMath

AssetClass = Literal["equity_index", "energy", "metals", "ag", "fx"]


class Instrument(BaseModel):
    """Immutable instrument spec with TopStep margins and session hours.

    All prices/sizes are ``Decimal``; session hours are ``HH:MM`` strings in
    America/Chicago (the timezone CME publishes specs in).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    cme_symbol: str
    description: str
    asset_class: AssetClass
    tick_size: Decimal
    tick_value: Decimal
    contract_size: Decimal
    currency: str = "USD"
    session_open: str
    session_close: str
    rth_open: str
    rth_close: str
    initial_margin: Decimal
    day_margin: Decimal
    min_stop_ticks: Decimal = Field(default=Decimal("4"))

    @property
    def tick_math(self) -> TickMath:
        """Return a TickMath facade bound to this instrument's tick params."""
        return TickMath(tick_size=self.tick_size, tick_value=self.tick_value)


class InstrumentCatalog(BaseModel):
    """Read-only catalog indexed by canonical symbol code (``NQ``, ``MES``, ...)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instruments: tuple[Instrument, ...]

    def get(self, symbol: str) -> Instrument:
        """Look up an instrument by canonical symbol. Raises ``KeyError`` on miss."""
        for inst in self.instruments:
            if inst.symbol == symbol:
                return inst
        raise KeyError(f"Unknown instrument: {symbol!r}")

    def __contains__(self, symbol: object) -> bool:
        return any(inst.symbol == symbol for inst in self.instruments)

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(inst.symbol for inst in self.instruments)


def load_catalog_from_yaml(path: str | Path) -> InstrumentCatalog:
    """Load and validate a catalog YAML file.

    Raises ``FileNotFoundError`` if the file is missing and ``pydantic.ValidationError``
    if any record fails validation (e.g. negative tick_size).
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Catalog YAML not found: {p}")
    with p.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    records = raw.get("instruments", [])
    return InstrumentCatalog(instruments=tuple(Instrument.model_validate(r) for r in records))
