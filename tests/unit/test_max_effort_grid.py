# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Maximum-Effort backtest sweep (feature #6)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the max-effort grid sweep."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from backtesting.sweep.max_effort_grid import (
    GridSpec,
    MAX_COMBINATIONS,
    MaxEffortGrid,
    SweepResult,
    expand_grid,
    rank_by,
)


def _spec(**over) -> GridSpec:
    defaults = dict(
        personas=("lewis", "damian", "joe"),
        timeframes_minutes=(1, 5, 15, 60),
        sessions=("rth", "eth"),
        indicator_sets=("macd", "rsi", "bb"),
        risk_multipliers=(Decimal("0.5"), Decimal("1.0")),
    )
    defaults.update(over)
    return GridSpec(**defaults)


class TestGridSpec:
    def test_total_combinations(self):
        spec = _spec()
        assert spec.total_combinations() == 3 * 4 * 2 * 3 * 2  # 144

    def test_rejects_empty_axis(self):
        with pytest.raises(ValidationError):
            _spec(personas=())

    def test_rejects_negative_timeframe(self):
        with pytest.raises(ValidationError):
            _spec(timeframes_minutes=(1, -5))

    def test_rejects_zero_risk_multiplier(self):
        with pytest.raises(ValidationError):
            _spec(risk_multipliers=(Decimal("0"),))

    def test_explosion_rejected(self):
        # 12 * 12 * 12 * 12 = 20,736 > 1728 cap
        big = GridSpec(
            personas=tuple(f"p{i}" for i in range(12)),
            timeframes_minutes=tuple(range(1, 13)),
            sessions=tuple(f"s{i}" for i in range(12)),
            indicator_sets=tuple(f"i{i}" for i in range(12)),
            risk_multipliers=(Decimal("1"),),
        )
        with pytest.raises(ValueError):
            big.validate_size()

    def test_at_cap_is_ok(self):
        # Build a grid that lands exactly at the cap.
        spec = GridSpec(
            personas=("a", "b", "c"),
            timeframes_minutes=(1, 5, 15, 60, 120, 240),
            sessions=("rth", "eth", "overnight"),
            indicator_sets=("i1", "i2", "i3", "i4"),
            risk_multipliers=tuple(Decimal(str(r)) for r in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)),
        )
        assert spec.total_combinations() == 3 * 6 * 3 * 4 * 8
        assert spec.total_combinations() == 1728 == MAX_COMBINATIONS
        spec.validate_size()  # no raise


class TestExpand:
    def test_product_count(self):
        spec = _spec(personas=("a",), timeframes_minutes=(1,), sessions=("s",),
                     indicator_sets=("x", "y"), risk_multipliers=(Decimal("1"),))
        rows = expand_grid(spec)
        assert len(rows) == 2
        assert {r.indicator_set for r in rows} == {"x", "y"}

    def test_every_axis_present_in_row(self):
        spec = _spec()
        rows = expand_grid(spec)
        sample = rows[0]
        assert sample.persona in spec.personas
        assert sample.timeframe_minutes in spec.timeframes_minutes
        assert sample.session in spec.sessions
        assert sample.indicator_set in spec.indicator_sets
        assert sample.risk_multiplier in spec.risk_multipliers

    def test_expand_over_size_cap_raises(self):
        big = GridSpec(
            personas=tuple(f"p{i}" for i in range(12)),
            timeframes_minutes=tuple(range(1, 13)),
            sessions=tuple(f"s{i}" for i in range(12)),
            indicator_sets=tuple(f"i{i}" for i in range(12)),
            risk_multipliers=(Decimal("1"),),
        )
        with pytest.raises(ValueError):
            expand_grid(big)


class TestSweepExecution:
    def test_sequential_run(self):
        spec = _spec(personas=("a", "b"), timeframes_minutes=(1,), sessions=("rth",),
                     indicator_sets=("i1",), risk_multipliers=(Decimal("1"),))

        def runner(r):
            return {"pnl": Decimal("10") if r.persona == "a" else Decimal("20")}

        grid = MaxEffortGrid(runner=runner, workers=1)
        results = grid.run(spec)
        assert len(results) == 2
        pnls = {r.spec.persona: r.metrics["pnl"] for r in results}
        assert pnls == {"a": Decimal("10"), "b": Decimal("20")}

    def test_worker_count_validation(self):
        with pytest.raises(ValueError):
            MaxEffortGrid(runner=lambda r: {}, workers=0)

    def test_parallel_run(self):
        spec = _spec(personas=tuple(f"p{i}" for i in range(10)),
                     timeframes_minutes=(1,), sessions=("rth",),
                     indicator_sets=("i1",), risk_multipliers=(Decimal("1"),))

        def runner(r):
            return {"pnl": Decimal(r.persona[1:])}

        grid = MaxEffortGrid(runner=runner, workers=4)
        results = grid.run(spec)
        assert len(results) == 10

    def test_runner_exception_captured(self):
        spec = _spec(personas=("ok", "boom"), timeframes_minutes=(1,),
                     sessions=("rth",), indicator_sets=("i1",),
                     risk_multipliers=(Decimal("1"),))

        def runner(r):
            if r.persona == "boom":
                raise RuntimeError("kaboom")
            return {"pnl": Decimal("5")}

        grid = MaxEffortGrid(runner=runner, workers=1)
        results = grid.run(spec)
        by_p = {r.spec.persona: r for r in results}
        assert by_p["ok"].ok is True
        assert by_p["boom"].ok is False
        assert "kaboom" in by_p["boom"].error

    def test_non_dict_runner_return_captured(self):
        spec = _spec(personas=("a",), timeframes_minutes=(1,), sessions=("rth",),
                     indicator_sets=("i1",), risk_multipliers=(Decimal("1"),))

        grid = MaxEffortGrid(runner=lambda r: "not a dict", workers=1)  # type: ignore[arg-type]
        results = grid.run(spec)
        assert results[0].ok is False
        assert "str" in results[0].error


class TestRankBy:
    def _mk(self, persona: str, pnl: Decimal | None, error: str | None = None) -> SweepResult:
        from backtesting.sweep.max_effort_grid import SweepRunSpec

        spec = SweepRunSpec(
            persona=persona, timeframe_minutes=1, session="rth",
            indicator_set="i", risk_multiplier=Decimal("1")
        )
        metrics: dict = {} if pnl is None else {"pnl": pnl}
        return SweepResult(spec=spec, metrics=metrics, error=error)

    def test_sort_desc(self):
        rows = [self._mk("a", Decimal("5")), self._mk("b", Decimal("10")), self._mk("c", Decimal("1"))]
        ranked = rank_by(rows, "pnl", descending=True)
        assert [r.spec.persona for r in ranked] == ["b", "a", "c"]

    def test_sort_asc(self):
        rows = [self._mk("a", Decimal("5")), self._mk("b", Decimal("10"))]
        ranked = rank_by(rows, "pnl", descending=False)
        assert [r.spec.persona for r in ranked] == ["a", "b"]

    def test_missing_metric_pushed_last(self):
        rows = [self._mk("a", Decimal("5")), self._mk("b", None)]
        ranked = rank_by(rows, "pnl", descending=True)
        assert ranked[-1].spec.persona == "b"

    def test_errored_rows_always_last(self):
        rows = [
            self._mk("ok", Decimal("5")),
            self._mk("err", Decimal("999"), error="boom"),
        ]
        ranked = rank_by(rows, "pnl", descending=True)
        assert ranked[0].spec.persona == "ok"
        assert ranked[1].spec.persona == "err"

    def test_float_and_int_metrics_coerced(self):
        rows = [self._mk("a", None), self._mk("b", None)]
        rows[0] = SweepResult(spec=rows[0].spec, metrics={"pnl": 5}, error=None)
        rows[1] = SweepResult(spec=rows[1].spec, metrics={"pnl": 3.0}, error=None)
        ranked = rank_by(rows, "pnl", descending=True)
        assert ranked[0].spec.persona == "a"
