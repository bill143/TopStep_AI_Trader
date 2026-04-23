"""KronosClient — local-inference wrapper with retry, timeout, and circuit breaker.

The Kronos model runs in-process (CPU) but we apply client-like reliability
patterns because even local inference can fail from OOM, numerical
instability, or corrupted weights.

Model download happens lazily on first call (or at container startup via
the lifespan hook). Weights are cached to the HF_HOME volume.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.contracts.ml import KronosPrediction

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------

class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerError(RuntimeError):
    """Raised when the circuit breaker is open."""


@dataclass
class CircuitBreaker:
    """Simple circuit breaker: trips after ``failure_threshold`` consecutive
    failures, resets after ``recovery_timeout`` seconds."""

    failure_threshold: int = 5
    recovery_timeout: float = 60.0

    _state: CircuitState = field(default=CircuitState.CLOSED, init=False)
    _failure_count: int = field(default=0, init=False)
    _last_failure_time: float = field(default=0.0, init=False)

    @property
    def state(self) -> CircuitState:
        if self._state is CircuitState.OPEN:
            if time.monotonic() - self._last_failure_time >= self.recovery_timeout:
                self._state = CircuitState.HALF_OPEN
        return self._state

    def record_success(self) -> None:
        self._failure_count = 0
        self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if self._failure_count >= self.failure_threshold:
            self._state = CircuitState.OPEN
            log.warning(
                "kronos circuit breaker OPEN after %d consecutive failures",
                self._failure_count,
            )

    def check(self) -> None:
        s = self.state
        if s is CircuitState.OPEN:
            raise CircuitBreakerError(
                f"Kronos circuit breaker is OPEN (failures={self._failure_count}). "
                f"Will retry after {self.recovery_timeout}s."
            )


# ---------------------------------------------------------------------------
# Timeout error
# ---------------------------------------------------------------------------

class KronosTimeoutError(TimeoutError):
    """Raised when inference exceeds the configured timeout."""


class KronosInferenceError(RuntimeError):
    """Raised when inference fails for a non-timeout reason."""


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

# Horizons are expressed as bar counts relative to a base timeframe.
# The Kronos model predicts N bars ahead; we map human-readable horizons
# to bar counts based on the bar timeframe.
HORIZON_BAR_MAP: dict[str, dict[str, int]] = {
    # For 1-minute bars:
    "1m": {"15m": 15, "1h": 60, "4h": 240},
    # For 5-minute bars:
    "5m": {"15m": 3, "1h": 12, "4h": 48},
    # For 15-minute bars:
    "15m": {"15m": 1, "1h": 4, "4h": 16},
    # For 1-hour bars:
    "1h": {"1h": 1, "4h": 4},
}


def _horizon_to_bars(timeframe: str, horizon: str) -> int:
    """Convert a human horizon (e.g. '1h') to a bar count for the given timeframe."""
    tf_map = HORIZON_BAR_MAP.get(timeframe, {})
    if horizon in tf_map:
        return tf_map[horizon]
    # Fallback: parse the horizon and timeframe numerically.
    def _parse_minutes(s: str) -> int:
        if s.endswith("h"):
            return int(s[:-1]) * 60
        if s.endswith("d"):
            return int(s[:-1]) * 1440
        return int(s.rstrip("m"))

    tf_mins = _parse_minutes(timeframe)
    h_mins = _parse_minutes(horizon)
    bars = max(1, h_mins // tf_mins)
    return bars


class KronosClient:
    """Wraps the Kronos KronosPredictor for local CPU inference.

    Reliability features:
    - Retry with exponential backoff (3 attempts by default)
    - Timeout per inference call (default 30s)
    - Circuit breaker (trips after 5 consecutive failures, 60s recovery)
    """

    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        circuit_failure_threshold: int = 5,
        circuit_recovery_timeout: float = 60.0,
    ) -> None:
        self.model_name = model_name or os.environ.get("KRONOS_MODEL", "kronos-small")
        self.device = device or os.environ.get("KRONOS_DEVICE", "cpu")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._predictor: Any = None
        self._model_version: str = self.model_name
        self._breaker = CircuitBreaker(
            failure_threshold=circuit_failure_threshold,
            recovery_timeout=circuit_recovery_timeout,
        )
        self._loaded = False

    # -- Model loading --------------------------------------------------------

    def load_model(self) -> None:
        """Download (if needed) and load the Kronos model + tokenizer.

        This is called at container startup via the API lifespan hook.
        Weights are cached to HF_HOME (persistent Docker volume).
        """
        if self._loaded:
            return

        try:
            import torch
            from huggingface_hub import hf_hub_download

            # The Kronos source repo ships model code alongside weights on HF.
            # We use the local adapter from _source_repos/Kronos/model/ which
            # is already on sys.path (or we import it dynamically).
            import importlib
            import sys
            from pathlib import Path

            # Add source repo to path if not already there.
            source_model_dir = Path(__file__).resolve().parents[4] / "_source_repos" / "Kronos"
            if str(source_model_dir) not in sys.path:
                sys.path.insert(0, str(source_model_dir))

            from model.kronos import Kronos as KronosModel
            from model.kronos import KronosPredictor, KronosTokenizer

            hf_repo = f"NeoQuasar/Kronos-{self.model_name.replace('kronos-', '')}"
            cache_dir = os.environ.get("HF_HOME", None)

            log.info("loading Kronos tokenizer from %s ...", hf_repo)
            tokenizer = KronosTokenizer.from_pretrained(
                hf_repo,
                subfolder="tokenizer",
                cache_dir=cache_dir,
            )

            log.info("loading Kronos model from %s ...", hf_repo)
            model = KronosModel.from_pretrained(
                hf_repo,
                subfolder="predictor",
                cache_dir=cache_dir,
            )

            self._predictor = KronosPredictor(
                model=model,
                tokenizer=tokenizer,
                device=self.device,
            )
            self._model_version = self.model_name
            self._loaded = True
            log.info("Kronos model loaded: %s on %s", self.model_name, self.device)

        except Exception as exc:
            log.error("Failed to load Kronos model: %s", exc)
            # Mark as loaded with None predictor — inference will raise.
            self._predictor = None
            raise KronosInferenceError(f"Model load failed: {exc}") from exc

    @property
    def is_loaded(self) -> bool:
        return self._loaded and self._predictor is not None

    # -- Inference ------------------------------------------------------------

    def _run_inference_sync(
        self,
        df: pd.DataFrame,
        x_timestamps: pd.DatetimeIndex,
        y_timestamps: pd.DatetimeIndex,
        pred_len: int,
    ) -> pd.DataFrame:
        """Synchronous inference — called inside a thread."""
        if self._predictor is None:
            raise KronosInferenceError("Kronos model not loaded")

        return self._predictor.predict(
            df=df,
            x_timestamp=x_timestamps,
            y_timestamp=y_timestamps,
            pred_len=pred_len,
            T=1.0,
            top_k=0,
            top_p=0.9,
            sample_count=5,
            verbose=False,
        )

    @retry(
        retry=retry_if_exception_type((KronosInferenceError, RuntimeError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=5),
        reraise=True,
    )
    async def _inference_with_retry(
        self,
        df: pd.DataFrame,
        x_timestamps: pd.DatetimeIndex,
        y_timestamps: pd.DatetimeIndex,
        pred_len: int,
    ) -> pd.DataFrame:
        """Run inference with retry and timeout."""
        loop = asyncio.get_running_loop()
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    self._run_inference_sync,
                    df,
                    x_timestamps,
                    y_timestamps,
                    pred_len,
                ),
                timeout=self.timeout_seconds,
            )
            self._breaker.record_success()
            return result
        except asyncio.TimeoutError:
            self._breaker.record_failure()
            raise KronosTimeoutError(
                f"Kronos inference timed out after {self.timeout_seconds}s"
            )
        except Exception:
            self._breaker.record_failure()
            raise

    async def predict(
        self,
        df: pd.DataFrame,
        x_timestamps: pd.DatetimeIndex,
        y_timestamps: pd.DatetimeIndex,
        pred_len: int,
        horizon: str = "1h",
        timeframe: str = "15m",
    ) -> KronosPrediction:
        """Run a single-horizon forecast.

        Args:
            df: OHLCV DataFrame (columns: open, high, low, close, volume).
            x_timestamps: Historical bar timestamps.
            y_timestamps: Future bar timestamps (length = pred_len).
            pred_len: Number of bars to predict.
            horizon: Human-readable horizon (e.g. '15m', '1h', '4h').
            timeframe: Bar timeframe (e.g. '15m', '1h').

        Returns:
            KronosPrediction with direction, probability_up, confidence, and range.
        """
        self._breaker.check()

        if not self._loaded:
            self.load_model()

        result_df = await self._inference_with_retry(
            df, x_timestamps, y_timestamps, pred_len
        )

        return self._interpret_prediction(result_df, df, horizon)

    def _interpret_prediction(
        self,
        pred_df: pd.DataFrame,
        input_df: pd.DataFrame,
        horizon: str,
    ) -> KronosPrediction:
        """Convert raw Kronos output to a KronosPrediction."""
        from datetime import datetime, timezone

        last_close = float(input_df["close"].iloc[-1])
        pred_close = float(pred_df["close"].iloc[-1])
        pred_high = float(pred_df["high"].max())
        pred_low = float(pred_df["low"].min())

        # Direction and probability
        delta = pred_close - last_close
        if abs(delta) / (last_close + 1e-9) < 0.0005:
            direction = "flat"
            prob_up = Decimal("0.50")
        elif delta > 0:
            direction = "up"
            # Scale probability based on magnitude relative to ATR-like range
            spread = pred_high - pred_low
            prob_up = Decimal(str(min(0.95, 0.5 + abs(delta) / (spread + 1e-9) * 0.5)))
        else:
            direction = "down"
            spread = pred_high - pred_low
            prob_up = Decimal(str(max(0.05, 0.5 - abs(delta) / (spread + 1e-9) * 0.5)))

        # Confidence: tighter predicted range → higher confidence
        range_pct = (pred_high - pred_low) / (last_close + 1e-9)
        confidence = Decimal(str(max(0.1, min(0.95, 1.0 - range_pct * 10))))

        return KronosPrediction(
            horizon=horizon,
            probability_up=prob_up.quantize(Decimal("0.001")),
            confidence=confidence.quantize(Decimal("0.001")),
            predicted_range=(
                Decimal(str(round(pred_low, 2))),
                Decimal(str(round(pred_high, 2))),
            ),
            direction=direction,
            predicted_close=Decimal(str(round(pred_close, 2))),
            model_version=self._model_version,
            generated_at=datetime.now(timezone.utc),
        )

    # -- Health ---------------------------------------------------------------

    @property
    def circuit_state(self) -> CircuitState:
        return self._breaker.state
