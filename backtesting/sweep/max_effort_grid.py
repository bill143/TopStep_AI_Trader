# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Maximum-Effort backtest sweep (1,728-run grid) (feature #6)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Parameter-grid generator and parallel sweep runner.

The spec calls for up to 1,728 runs across
``persona x timeframe x session x indicator_set x risk_multiplier``.
This module provides:

  * a ``GridSpec`` Pydantic model capturing the axes,
  * a Cartesian expander that yields ``SweepRunSpec`` rows,
  * a ``MaxEffortGrid`` that executes a user-provided ``runner`` callable
    over every row using ``concurrent.futures`` - sequential by default so
    tests stay deterministic; parallel opt-in via ``workers`` parameter.

The runner is a plain callable: tests inject a deterministic stub; real
backtests plug in the sweep engine from Step 2.
"""

from __future__ import annotations

import itertools
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Iterable

from pydantic import BaseModel, ConfigDict, Field, field_validator

log = logging.getLogger(__name__)

MAX_COMBINATIONS = 1728  # 3 x 4 x 4 x 3 x 12 is one example packing


class GridSpec(BaseModel):
    """Axes of the parameter sweep.

    Any axis with a single value behaves like a filter; multi-value axes
    contribute to the Cartesian product. Validation enforces the
    ``<= MAX_COMBINATIONS`` cap.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    personas: tuple[str, ...] = Field(min_length=1)
    timeframes_minutes: tuple[int, ...] = Field(min_length=1)
    sessions: tuple[str, ...] = Field(min_length=1)
    indicator_sets: tuple[str, ...] = Field(min_length=1)
    risk_multipliers: tuple[Decimal, ...] = Field(min_length=1)

    @field_validator("timeframes_minutes")
    @classmethod
    def _positive_tfs(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        for tf in v:
            if tf <= 0:
                raise ValueError(f"timeframe must be > 0, got {tf}")
        return v

    @field_validator("risk_multipliers")
    @classmethod
    def _positive_risk(cls, v: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
        for r in v:
            if r <= Decimal("0"):
                raise ValueError(f"risk_multiplier must be > 0, got {r}")
        return v

    def total_combinations(self) -> int:
        return (
            len(self.personas)
            * len(self.timeframes_minutes)
            * len(self.sessions)
            * len(self.indicator_sets)
            * len(self.risk_multipliers)
        )

    def validate_size(self) -> None:
        n = self.total_combinations()
        if n > MAX_COMBINATIONS:
            raise ValueError(
                f"Grid explodes to {n} combinations (cap {MAX_COMBINATIONS}). "
                "Narrow one of the axes."
            )


@dataclass(frozen=True)
class SweepRunSpec:
    """One row of the sweep grid."""

    persona: str
    timeframe_minutes: int
    session: str
    indicator_set: str
    risk_multiplier: Decimal


@dataclass(frozen=True)
class SweepResult:
    """Runner output: spec + a metrics dict keyed by metric name."""

    spec: SweepRunSpec
    metrics: dict[str, Decimal | int | float | str]
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def expand_grid(spec: GridSpec) -> list[SweepRunSpec]:
    """Materialise the Cartesian product of ``spec``."""
    spec.validate_size()
    rows: list[SweepRunSpec] = []
    for persona, tf, session, indset, risk in itertools.product(
        spec.personas,
        spec.timeframes_minutes,
        spec.sessions,
        spec.indicator_sets,
        spec.risk_multipliers,
    ):
        rows.append(
            SweepRunSpec(
                persona=persona,
                timeframe_minutes=tf,
                session=session,
                indicator_set=indset,
                risk_multiplier=risk,
            )
        )
    return rows


class MaxEffortGrid:
    """Runner for a ``GridSpec`` using an injected per-row backtest callable.

    The callable signature is ``(SweepRunSpec) -> dict[str, ...]`` - it
    returns the metrics for that run. Exceptions inside the callable are
    caught and recorded as ``SweepResult.error``; the sweep continues.
    """

    def __init__(
        self,
        runner: Callable[[SweepRunSpec], dict[str, Decimal | int | float | str]],
        workers: int = 1,
    ) -> None:
        if workers < 1:
            raise ValueError(f"workers must be >= 1, got {workers}")
        self._runner = runner
        self._workers = int(workers)

    def run(self, spec: GridSpec) -> list[SweepResult]:
        rows = expand_grid(spec)
        if self._workers == 1:
            return [self._run_one(row) for row in rows]
        # Threaded: appropriate for GIL-releasing backtest kernels (I/O, numpy).
        results: list[SweepResult] = []
        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            futures = {pool.submit(self._run_one, row): row for row in rows}
            for fut in as_completed(futures):
                results.append(fut.result())
        return results

    def _run_one(self, row: SweepRunSpec) -> SweepResult:
        try:
            metrics = self._runner(row)
            if not isinstance(metrics, dict):
                return SweepResult(spec=row, metrics={}, error=f"runner returned {type(metrics).__name__}")
            return SweepResult(spec=row, metrics=dict(metrics))
        except Exception as exc:
            log.exception("sweep runner raised for %s", row)
            return SweepResult(spec=row, metrics={}, error=f"{type(exc).__name__}: {exc}")


def rank_by(
    results: Iterable[SweepResult],
    metric: str,
    descending: bool = True,
) -> list[SweepResult]:
    """Sort results by a metric value.

    Ordering (regardless of direction):
        1) rows with the metric present, sorted by value (asc or desc)
        2) rows with the metric missing (preserve input order)
        3) errored rows (always last)
    """
    all_rows = list(results)
    err_rows = [r for r in all_rows if not r.ok]
    ok_rows = [r for r in all_rows if r.ok]

    present = [r for r in ok_rows if metric in r.metrics]
    missing = [r for r in ok_rows if metric not in r.metrics]

    def key(r: SweepResult):
        v = r.metrics[metric]
        return v if isinstance(v, Decimal) else Decimal(str(v))

    present_sorted = sorted(present, key=key, reverse=descending)
    return present_sorted + missing + err_rows
