"""Tests for KronosContextFormatter."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.contracts.ml import KronosPrediction
from app.services.ml.kronos.formatter import KronosContextFormatter


def _pred(direction: str = "up", horizon: str = "1h") -> KronosPrediction:
    return KronosPrediction(
        horizon=horizon,
        probability_up=Decimal("0.70"),
        confidence=Decimal("0.65"),
        predicted_range=(Decimal("20100"), Decimal("20200")),
        direction=direction,
        predicted_close=Decimal("20150"),
        model_version="test",
        generated_at=datetime(2026, 4, 22, 12, 0, tzinfo=timezone.utc),
    )


class TestRender:
    def test_empty_predictions(self):
        text = KronosContextFormatter.render([])
        assert "unavailable" in text

    def test_single_prediction(self):
        text = KronosContextFormatter.render([_pred()], symbol="NQ")
        assert "NQ" in text
        assert "BULLISH" in text
        assert "0.70" in text
        assert "20100" in text

    def test_multiple_horizons(self):
        preds = [
            _pred("up", "15m"),
            _pred("down", "1h"),
            _pred("flat", "4h"),
        ]
        text = KronosContextFormatter.render(preds)
        assert "15m" in text
        assert "1h" in text
        assert "4h" in text
        assert "BULLISH" in text
        assert "BEARISH" in text
        assert "NEUTRAL" in text


class TestRenderSingle:
    def test_dict_format(self):
        result = KronosContextFormatter.render_single(_pred("up"))
        assert result["direction"] == "up"
        assert result["confidence"] == 0.65
        assert result["probability_up"] == 0.70
        assert "horizon_bars" in result
