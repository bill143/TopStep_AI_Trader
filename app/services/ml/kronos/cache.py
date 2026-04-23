"""KronosCache — Redis-backed TTL cache for Kronos predictions.

Cache key: ``kronos:{symbol}:{timeframe}:{bar_close_timestamp}``
TTL: from env var KRONOS_CACHE_TTL_SECONDS (default 60).

Avoids redundant inference when multiple consumers (API, agents, dashboard)
request the same forecast within the TTL window.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.contracts.ml import KronosPrediction

log = logging.getLogger(__name__)

_DEFAULT_TTL = 60


class _DecimalEncoder(json.JSONEncoder):
    """JSON encoder that handles Decimal and datetime."""

    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return str(o)
        if isinstance(o, datetime):
            return o.isoformat()
        return super().default(o)


def _cache_key(symbol: str, timeframe: str, bar_close_ts: str) -> str:
    return f"kronos:{symbol}:{timeframe}:{bar_close_ts}"


class KronosCache:
    """Redis-backed TTL cache for Kronos predictions.

    If Redis is unavailable, operations silently no-op (the system degrades
    gracefully to uncached inference).
    """

    def __init__(self, redis_client: Any = None, ttl: int | None = None) -> None:
        self._redis = redis_client
        self._ttl = ttl or int(os.environ.get("KRONOS_CACHE_TTL_SECONDS", _DEFAULT_TTL))

    async def get(
        self,
        symbol: str,
        timeframe: str,
        bar_close_ts: str,
    ) -> list[KronosPrediction] | None:
        """Retrieve cached predictions. Returns None on miss or Redis error."""
        if self._redis is None:
            return None
        key = _cache_key(symbol, timeframe, bar_close_ts)
        try:
            raw = await self._redis.get(key)
            if raw is None:
                return None
            data = json.loads(raw)
            return [_deserialize_prediction(d) for d in data]
        except Exception:
            log.debug("kronos cache get failed for %s", key, exc_info=True)
            return None

    async def put(
        self,
        symbol: str,
        timeframe: str,
        bar_close_ts: str,
        predictions: list[KronosPrediction],
    ) -> None:
        """Store predictions in cache with TTL."""
        if self._redis is None:
            return
        key = _cache_key(symbol, timeframe, bar_close_ts)
        try:
            payload = json.dumps(
                [_serialize_prediction(p) for p in predictions],
                cls=_DecimalEncoder,
            )
            await self._redis.setex(key, self._ttl, payload)
        except Exception:
            log.debug("kronos cache put failed for %s", key, exc_info=True)

    async def invalidate(
        self,
        symbol: str,
        timeframe: str,
        bar_close_ts: str,
    ) -> None:
        """Remove a specific cache entry."""
        if self._redis is None:
            return
        key = _cache_key(symbol, timeframe, bar_close_ts)
        try:
            await self._redis.delete(key)
        except Exception:
            log.debug("kronos cache invalidate failed for %s", key, exc_info=True)


def _serialize_prediction(p: KronosPrediction) -> dict[str, Any]:
    return p.model_dump(mode="json")


def _deserialize_prediction(d: dict[str, Any]) -> KronosPrediction:
    # Handle tuple deserialization for predicted_range.
    if "predicted_range" in d and isinstance(d["predicted_range"], list):
        d["predicted_range"] = tuple(d["predicted_range"])
    return KronosPrediction.model_validate(d)
