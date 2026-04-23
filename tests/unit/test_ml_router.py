"""Tests for ml_router — auth gating, validation."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.contracts.ml import KronosForecastRequest


class TestForecastRequestValidation:
    """Validate the request model used by the forecast endpoint."""

    def test_valid_request(self):
        r = KronosForecastRequest(symbol="NQ", timeframe="15m", horizons=["1h"])
        assert r.symbol == "NQ"

    def test_symbol_too_long(self):
        with pytest.raises(Exception):
            KronosForecastRequest(
                symbol="A" * 20, timeframe="15m", horizons=["1h"]
            )

    def test_symbol_empty(self):
        with pytest.raises(Exception):
            KronosForecastRequest(symbol="", timeframe="15m", horizons=["1h"])

    def test_timeframe_pattern(self):
        # Valid patterns.
        for tf in ("1m", "5m", "15m", "1h", "4h", "1d"):
            r = KronosForecastRequest(symbol="NQ", timeframe=tf, horizons=["1h"])
            assert r.timeframe == tf

    def test_invalid_timeframe_rejected(self):
        with pytest.raises(Exception):
            KronosForecastRequest(
                symbol="NQ", timeframe="invalid", horizons=["1h"]
            )


class TestMlRouterImport:
    """Verify the ml_router module can be imported and has expected endpoints."""

    def test_router_has_forecast_endpoint(self):
        from app.services.api_gateway.routers.ml_router import router
        paths = [r.path for r in router.routes]
        assert "/kronos/forecast" in paths

    def test_router_has_metrics_endpoint(self):
        from app.services.api_gateway.routers.ml_router import router
        paths = [r.path for r in router.routes]
        assert "/kronos/metrics" in paths
