"""Tests for KronosCache — hit, miss, expiry."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.contracts.ml import KronosPrediction
from app.services.ml.kronos.cache import KronosCache, _cache_key


def _make_prediction(**overrides) -> KronosPrediction:
    defaults = {
        "horizon": "1h",
        "probability_up": Decimal("0.65"),
        "confidence": Decimal("0.72"),
        "predicted_range": (Decimal("20100.00"), Decimal("20200.00")),
        "direction": "up",
        "predicted_close": Decimal("20150.00"),
        "model_version": "kronos-small",
        "generated_at": datetime(2026, 4, 22, 12, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    return KronosPrediction(**defaults)


class TestCacheKey:
    def test_format(self):
        key = _cache_key("NQ", "15m", "2026-04-22T12:00:00")
        assert key == "kronos:NQ:15m:2026-04-22T12:00:00"


class TestKronosCacheNoRedis:
    """Cache degrades gracefully when Redis is not available."""

    @pytest.mark.asyncio
    async def test_get_returns_none_without_redis(self):
        cache = KronosCache(redis_client=None)
        result = await cache.get("NQ", "15m", "ts")
        assert result is None

    @pytest.mark.asyncio
    async def test_put_is_noop_without_redis(self):
        cache = KronosCache(redis_client=None)
        pred = _make_prediction()
        await cache.put("NQ", "15m", "ts", [pred])
        # No exception, no effect.

    @pytest.mark.asyncio
    async def test_invalidate_is_noop_without_redis(self):
        cache = KronosCache(redis_client=None)
        await cache.invalidate("NQ", "15m", "ts")


class TestKronosCacheWithMockRedis:
    @pytest.fixture
    def mock_redis(self):
        redis = AsyncMock()
        redis.get = AsyncMock(return_value=None)
        redis.setex = AsyncMock()
        redis.delete = AsyncMock()
        return redis

    @pytest.mark.asyncio
    async def test_cache_miss(self, mock_redis):
        cache = KronosCache(redis_client=mock_redis, ttl=60)
        result = await cache.get("NQ", "15m", "ts")
        assert result is None
        mock_redis.get.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_cache_hit(self, mock_redis):
        pred = _make_prediction()
        stored = json.dumps([pred.model_dump(mode="json")])
        mock_redis.get = AsyncMock(return_value=stored)

        cache = KronosCache(redis_client=mock_redis, ttl=60)
        result = await cache.get("NQ", "15m", "ts")
        assert result is not None
        assert len(result) == 1
        assert result[0].direction == "up"
        assert result[0].horizon == "1h"

    @pytest.mark.asyncio
    async def test_put_calls_setex(self, mock_redis):
        cache = KronosCache(redis_client=mock_redis, ttl=120)
        pred = _make_prediction()
        await cache.put("NQ", "15m", "ts", [pred])
        mock_redis.setex.assert_awaited_once()
        args = mock_redis.setex.call_args
        assert args[0][0] == "kronos:NQ:15m:ts"
        assert args[0][1] == 120

    @pytest.mark.asyncio
    async def test_invalidate_calls_delete(self, mock_redis):
        cache = KronosCache(redis_client=mock_redis)
        await cache.invalidate("NQ", "15m", "ts")
        mock_redis.delete.assert_awaited_once_with("kronos:NQ:15m:ts")

    @pytest.mark.asyncio
    async def test_cache_error_is_silent(self, mock_redis):
        mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis down"))
        cache = KronosCache(redis_client=mock_redis)
        result = await cache.get("NQ", "15m", "ts")
        assert result is None  # Degrades gracefully.
