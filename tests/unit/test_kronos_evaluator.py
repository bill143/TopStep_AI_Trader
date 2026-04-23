"""Tests for KronosEvaluator — accuracy math, record/evaluate workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.contracts.ml import KronosPrediction
from app.services.ml.kronos.evaluator import KronosEvaluator


def _pred(direction: str = "up") -> KronosPrediction:
    return KronosPrediction(
        horizon="1h",
        probability_up=Decimal("0.70"),
        confidence=Decimal("0.65"),
        predicted_range=(Decimal("20100"), Decimal("20200")),
        direction=direction,
        model_version="test",
        generated_at=datetime(2026, 4, 22, 12, 0, tzinfo=timezone.utc),
    )


class TestKronosEvaluator:
    @pytest.mark.asyncio
    async def test_record_and_evaluate_correct(self):
        ev = KronosEvaluator()
        pred_id = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))
        result = await ev.evaluate(pred_id, actual_close=20200, original_close=20100)
        assert result is True

    @pytest.mark.asyncio
    async def test_record_and_evaluate_incorrect(self):
        ev = KronosEvaluator()
        pred_id = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))
        result = await ev.evaluate(pred_id, actual_close=20000, original_close=20100)
        assert result is False

    @pytest.mark.asyncio
    async def test_evaluate_flat_outcome(self):
        ev = KronosEvaluator()
        pred_id = await ev.record_prediction("NQ", "15m", "1h", _pred("flat"))
        # A tiny move is considered flat.
        result = await ev.evaluate(pred_id, actual_close=20100.05, original_close=20100)
        assert result is True

    @pytest.mark.asyncio
    async def test_evaluate_unknown_id_returns_none(self):
        ev = KronosEvaluator()
        result = await ev.evaluate("nonexistent-id", 100, 100)
        assert result is None

    @pytest.mark.asyncio
    async def test_metrics_empty(self):
        ev = KronosEvaluator()
        metrics = await ev.get_metrics()
        assert metrics == []

    @pytest.mark.asyncio
    async def test_metrics_after_evaluations(self):
        ev = KronosEvaluator()

        # Record 3 predictions, evaluate 2 correct, 1 incorrect.
        id1 = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))
        id2 = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))
        id3 = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))

        await ev.evaluate(id1, actual_close=20200, original_close=20100)  # correct
        await ev.evaluate(id2, actual_close=20200, original_close=20100)  # correct
        await ev.evaluate(id3, actual_close=20000, original_close=20100)  # incorrect

        metrics = await ev.get_metrics()
        assert len(metrics) == 1
        m = metrics[0]
        assert m.symbol == "NQ"
        assert m.total_predictions == 3
        assert m.correct_predictions == 2
        assert float(m.accuracy) == pytest.approx(0.6667, abs=0.001)

    @pytest.mark.asyncio
    async def test_metrics_filtered_by_symbol(self):
        ev = KronosEvaluator()
        id1 = await ev.record_prediction("NQ", "15m", "1h", _pred("up"))
        id2 = await ev.record_prediction("ES", "15m", "1h", _pred("down"))
        await ev.evaluate(id1, actual_close=20200, original_close=20100)
        await ev.evaluate(id2, actual_close=20000, original_close=20100)

        nq_metrics = await ev.get_metrics(symbol="NQ")
        assert len(nq_metrics) == 1
        assert nq_metrics[0].symbol == "NQ"
