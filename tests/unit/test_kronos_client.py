"""Tests for KronosClient — circuit breaker, retry, timeout, error handling."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from app.services.ml.kronos.client import (
    CircuitBreaker,
    CircuitBreakerError,
    CircuitState,
    KronosClient,
    KronosInferenceError,
    KronosTimeoutError,
    _horizon_to_bars,
)


class TestCircuitBreaker:
    def test_starts_closed(self):
        cb = CircuitBreaker()
        assert cb.state is CircuitState.CLOSED

    def test_stays_closed_after_fewer_failures(self):
        cb = CircuitBreaker(failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        assert cb.state is CircuitState.CLOSED

    def test_opens_after_threshold_failures(self):
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure()
        assert cb.state is CircuitState.OPEN

    def test_resets_on_success(self):
        cb = CircuitBreaker(failure_threshold=2)
        cb.record_failure()
        cb.record_success()
        cb.record_failure()
        assert cb.state is CircuitState.CLOSED

    def test_check_raises_when_open(self):
        cb = CircuitBreaker(failure_threshold=1)
        cb.record_failure()
        with pytest.raises(CircuitBreakerError):
            cb.check()

    def test_half_open_after_recovery_timeout(self):
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        cb.record_failure()
        import time
        time.sleep(0.02)
        assert cb.state is CircuitState.HALF_OPEN


class TestHorizonToBars:
    def test_known_mappings(self):
        assert _horizon_to_bars("1m", "15m") == 15
        assert _horizon_to_bars("1m", "1h") == 60
        assert _horizon_to_bars("15m", "1h") == 4
        assert _horizon_to_bars("15m", "4h") == 16

    def test_fallback_parsing(self):
        assert _horizon_to_bars("5m", "30m") == 6
        assert _horizon_to_bars("1h", "1d") == 24


class TestKronosClient:
    def test_default_config_from_env(self):
        with patch.dict("os.environ", {"KRONOS_MODEL": "kronos-base", "KRONOS_DEVICE": "cpu"}):
            client = KronosClient()
            assert client.model_name == "kronos-base"
            assert client.device == "cpu"

    def test_not_loaded_initially(self):
        client = KronosClient()
        assert not client.is_loaded

    def test_circuit_state_exposed(self):
        client = KronosClient()
        assert client.circuit_state is CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_predict_raises_when_circuit_open(self):
        client = KronosClient(circuit_failure_threshold=1)
        client._breaker.record_failure()
        df = pd.DataFrame({"open": [1], "high": [2], "low": [0.5], "close": [1.5], "volume": [100]})
        x_ts = pd.DatetimeIndex(["2026-01-01"])
        y_ts = pd.DatetimeIndex(["2026-01-02"])
        with pytest.raises(CircuitBreakerError):
            await client.predict(df, x_ts, y_ts, 1)

    def test_interpret_prediction_up(self):
        client = KronosClient()
        client._model_version = "test"
        input_df = pd.DataFrame({
            "open": [100.0], "high": [101.0], "low": [99.0],
            "close": [100.0], "volume": [1000]
        })
        pred_df = pd.DataFrame({
            "open": [100.5], "high": [102.0], "low": [99.5],
            "close": [101.5], "volume": [1200]
        })
        result = client._interpret_prediction(pred_df, input_df, "1h")
        assert result.direction == "up"
        assert result.probability_up > Decimal("0.5")
        assert result.horizon == "1h"

    def test_interpret_prediction_down(self):
        client = KronosClient()
        client._model_version = "test"
        input_df = pd.DataFrame({
            "open": [100.0], "high": [101.0], "low": [99.0],
            "close": [100.0], "volume": [1000]
        })
        pred_df = pd.DataFrame({
            "open": [99.0], "high": [100.0], "low": [97.0],
            "close": [98.0], "volume": [1200]
        })
        result = client._interpret_prediction(pred_df, input_df, "15m")
        assert result.direction == "down"
        assert result.probability_up < Decimal("0.5")

    def test_interpret_prediction_flat(self):
        client = KronosClient()
        client._model_version = "test"
        input_df = pd.DataFrame({
            "open": [100.0], "high": [100.01], "low": [99.99],
            "close": [100.0], "volume": [1000]
        })
        pred_df = pd.DataFrame({
            "open": [100.0], "high": [100.01], "low": [99.99],
            "close": [100.0], "volume": [1000]
        })
        result = client._interpret_prediction(pred_df, input_df, "4h")
        assert result.direction == "flat"
