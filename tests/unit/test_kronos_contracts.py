"""Tests for Kronos ML contracts — Pydantic model validation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.contracts.ml import (
    KronosForecastRequest,
    KronosMetricsResponse,
    KronosPrediction,
)


class TestKronosPrediction:
    def test_valid_prediction(self):
        p = KronosPrediction(
            horizon="1h",
            probability_up=Decimal("0.65"),
            confidence=Decimal("0.72"),
            predicted_range=(Decimal("20100"), Decimal("20200")),
            direction="up",
        )
        assert p.direction == "up"
        assert p.model_version == "kronos-small"

    def test_rejects_invalid_probability(self):
        with pytest.raises(Exception):
            KronosPrediction(
                horizon="1h",
                probability_up=Decimal("1.5"),
                confidence=Decimal("0.5"),
                predicted_range=(Decimal("100"), Decimal("200")),
                direction="up",
            )

    def test_direction_literals(self):
        for d in ("up", "down", "flat"):
            p = KronosPrediction(
                horizon="15m",
                probability_up=Decimal("0.5"),
                confidence=Decimal("0.5"),
                predicted_range=(Decimal("100"), Decimal("200")),
                direction=d,
            )
            assert p.direction == d


class TestKronosForecastRequest:
    def test_valid_request(self):
        r = KronosForecastRequest(
            symbol="NQ", timeframe="15m", horizons=["15m", "1h"]
        )
        assert r.symbol == "NQ"

    def test_rejects_bad_timeframe(self):
        with pytest.raises(Exception):
            KronosForecastRequest(
                symbol="NQ", timeframe="abc", horizons=["1h"]
            )

    def test_rejects_empty_horizons(self):
        with pytest.raises(Exception):
            KronosForecastRequest(
                symbol="NQ", timeframe="15m", horizons=[]
            )
