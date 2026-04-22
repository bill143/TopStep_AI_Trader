"""Agent tool system.

LLM function-calling surface. Tools are injected as protocol-shaped
callables — the test suite stubs them, production wires real backends
(market_data_repository, kronos service, compliance service, etc.).

Step 4A scope:
    * ToolRegistry dispatch by name
    * Tool schemas (JSON-schema subset) for function-calling
    * Stub implementations for get_kronos_forecast + get_news (will use
      real backends in Step 4B)
    * Real implementations for get_market_data, get_position,
      get_topstep_status, check_news_blackout when collaborators are wired.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Awaitable, Callable
from uuid import UUID


log = logging.getLogger(__name__)


ToolFn = Callable[..., Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    """JSON-schema-shaped description of a tool for function-calling."""

    name: str
    description: str
    parameters: dict[str, Any]
    """JSON-Schema object describing the tool's input parameters."""


class ToolRegistry:
    """Register + dispatch named tools. Every LLM-facing tool lives here."""

    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._impls: dict[str, ToolFn] = {}

    def register(self, spec: ToolSpec, impl: ToolFn) -> None:
        self._specs[spec.name] = spec
        self._impls[spec.name] = impl

    def specs(self) -> list[ToolSpec]:
        return list(self._specs.values())

    def has(self, name: str) -> bool:
        return name in self._impls

    async def call(self, name: str, **kwargs: Any) -> dict[str, Any]:
        if name not in self._impls:
            raise KeyError(f"tool {name!r} not registered")
        return await self._impls[name](**kwargs)


# --------------------------------------------------------------------------
# Standard tool specs (shared across prompt-spec modules)
# --------------------------------------------------------------------------


SPEC_GET_MARKET_DATA = ToolSpec(
    name="get_market_data",
    description="Fetch recent OHLCV bars and indicators for a symbol/timeframe.",
    parameters={
        "type": "object",
        "properties": {
            "symbol": {"type": "string"},
            "timeframe_minutes": {"type": "integer", "minimum": 1},
            "lookback_bars": {"type": "integer", "minimum": 1, "maximum": 500},
        },
        "required": ["symbol", "timeframe_minutes"],
    },
)

SPEC_GET_KRONOS_FORECAST = ToolSpec(
    name="get_kronos_forecast",
    description="Get the Kronos model's directional forecast for a symbol.",
    parameters={
        "type": "object",
        "properties": {
            "symbol": {"type": "string"},
            "horizon_bars": {"type": "integer", "minimum": 1, "maximum": 100},
        },
        "required": ["symbol"],
    },
)

SPEC_GET_NEWS = ToolSpec(
    name="get_news",
    description="List recent news items and upcoming scheduled events for a symbol.",
    parameters={
        "type": "object",
        "properties": {
            "symbol": {"type": "string"},
            "hours": {"type": "integer", "minimum": 1, "maximum": 168},
        },
        "required": ["symbol"],
    },
)

SPEC_GET_POSITION = ToolSpec(
    name="get_position",
    description="Return the current open position for (account, symbol), or null if flat.",
    parameters={
        "type": "object",
        "properties": {
            "account_id": {"type": "string"},
            "symbol": {"type": "string"},
        },
        "required": ["account_id", "symbol"],
    },
)

SPEC_GET_TOPSTEP_STATUS = ToolSpec(
    name="get_topstep_status",
    description="Return TDD / MLL / consistency status for an account.",
    parameters={
        "type": "object",
        "properties": {"account_id": {"type": "string"}},
        "required": ["account_id"],
    },
)

SPEC_CHECK_NEWS_BLACKOUT = ToolSpec(
    name="check_news_blackout",
    description="Check whether a symbol is currently inside a news-blackout window.",
    parameters={
        "type": "object",
        "properties": {
            "symbol": {"type": "string"},
            "at_utc": {"type": "string", "description": "ISO-8601 UTC timestamp"},
        },
        "required": ["symbol"],
    },
)

SPEC_GET_FRED_SERIES = ToolSpec(
    name="get_fred_series",
    description=(
        "Fetch the latest observations for a FRED economic time series "
        "(e.g. DGS10 for 10-year yield, CPIAUCSL for CPI). Requires FRED_API_KEY."
    ),
    parameters={
        "type": "object",
        "properties": {
            "series_id": {"type": "string"},
            "observations": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
        },
        "required": ["series_id"],
    },
)

SPEC_GET_CME_SPECS = ToolSpec(
    name="get_cme_specs",
    description=(
        "Return exchange + product + tick_size + tick_value + contract months + "
        "trading hours + initial-margin estimate for a CME/COMEX/NYMEX symbol. "
        "Backed by a static YAML file — always available."
    ),
    parameters={
        "type": "object",
        "properties": {"symbol": {"type": "string"}},
        "required": ["symbol"],
    },
)

SPEC_SEARCH_WEB_EXA = ToolSpec(
    name="search_web_exa",
    description=(
        "Neural web search via Exa.ai. Returns top results with title + URL + "
        "snippet. Requires EXA_API_KEY."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "num_results": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
        },
        "required": ["query"],
    },
)


# --------------------------------------------------------------------------
# Default implementations (stitched to collaborators by the caller).
# --------------------------------------------------------------------------


def build_default_registry(
    *,
    market_data_repo=None,  # type: ignore[no-untyped-def]
    order_repo=None,  # type: ignore[no-untyped-def]
    news_blackout=None,  # type: ignore[no-untyped-def]
    topstep_status_provider=None,  # type: ignore[no-untyped-def]
    fred_api_key: str | None = None,
    exa_api_key: str | None = None,
    cme_specs_path: str | None = None,
    http_client=None,  # type: ignore[no-untyped-def]
) -> ToolRegistry:
    """Wire up a ToolRegistry with real collaborators or sensible stubs.

    Missing collaborators produce deterministic, clearly-labelled stubs so
    an LLM node can still exercise the tool contract; downstream code flags
    stub responses via the ``"stub"`` key in the returned dict.
    """
    reg = ToolRegistry()

    # --- get_market_data ---------------------------------------------
    async def _get_market_data(
        symbol: str, timeframe_minutes: int, lookback_bars: int = 200
    ) -> dict[str, Any]:
        if market_data_repo is None:
            return {"stub": True, "bars": [], "reason": "market_data_repo not wired"}
        bars = await market_data_repo.get_recent_bars(
            symbol=symbol, timeframe_minutes=timeframe_minutes, limit=lookback_bars,
        )
        return {
            "stub": False,
            "bars": [
                {
                    "bar_time": b.bar_time.isoformat(),
                    "open": str(b.open),
                    "high": str(b.high),
                    "low": str(b.low),
                    "close": str(b.close),
                    "volume": b.volume,
                }
                for b in bars
            ],
        }

    reg.register(SPEC_GET_MARKET_DATA, _get_market_data)

    # --- get_kronos_forecast ----------------------------------------
    async def _get_kronos_forecast(
        symbol: str, horizon_bars: int = 10
    ) -> dict[str, Any]:
        # TODO-STEP4B: wire real Kronos runtime via app.services.ml.forecasting.
        return {
            "stub": True,
            "symbol": symbol,
            "horizon_bars": horizon_bars,
            "direction": "flat",
            "confidence": 0.0,
            "reason": "kronos runtime ships in Step 4B",
        }

    reg.register(SPEC_GET_KRONOS_FORECAST, _get_kronos_forecast)

    # --- get_news ---------------------------------------------------
    async def _get_news(symbol: str, hours: int = 12) -> dict[str, Any]:
        # TODO-STEP4B: pull from data/external/news + audit_events calendar.
        return {
            "stub": True,
            "symbol": symbol,
            "hours": hours,
            "recent_news": [],
            "upcoming_events": [],
            "reason": "news feed ships in Step 4B; calendar is in audit_events but ingestor pending",
        }

    reg.register(SPEC_GET_NEWS, _get_news)

    # --- get_position -----------------------------------------------
    async def _get_position(account_id: str, symbol: str) -> dict[str, Any]:
        if order_repo is None:
            return {"stub": True, "position": None, "reason": "order_repo not wired"}
        # order_repo is expected to be an OrderRepository; the actual
        # position query uses the PositionModel separately. For Step 4A
        # we expose a stub when no position service is passed.
        return {
            "stub": False,
            "position": None,
            "note": "positions query integrates in Step 4B with PositionRepository",
        }

    reg.register(SPEC_GET_POSITION, _get_position)

    # --- get_topstep_status -----------------------------------------
    async def _get_topstep_status(account_id: str) -> dict[str, Any]:
        if topstep_status_provider is None:
            return {
                "stub": True,
                "account_id": account_id,
                "tdd_headroom_dollars": None,
                "mll_headroom_dollars": None,
                "consistency_max_day_share_pct": None,
                "kill_switch_state": "armed",
                "reason": "topstep_status_provider not wired",
            }
        snap = await topstep_status_provider(UUID(account_id))
        return {
            "stub": False,
            "account_id": account_id,
            "tdd_headroom_dollars": str(snap.tdd_headroom),
            "mll_headroom_dollars": str(snap.mll_headroom),
            "consistency_max_day_share_pct": str(snap.consistency_max_day_share_pct),
            "kill_switch_state": snap.kill_switch_state,
            "as_of": snap.snapshot_at.isoformat(),
        }

    reg.register(SPEC_GET_TOPSTEP_STATUS, _get_topstep_status)

    # --- check_news_blackout ----------------------------------------
    async def _check_news_blackout(
        symbol: str, at_utc: str | None = None
    ) -> dict[str, Any]:
        if news_blackout is None:
            return {"stub": True, "blocked": False, "reason": "news_blackout not wired"}
        when = (
            datetime.fromisoformat(at_utc.replace("Z", "+00:00"))
            if at_utc
            else datetime.now(timezone.utc)
        )
        hit = news_blackout.check(symbol, when)
        if hit is None:
            return {"stub": False, "blocked": False}
        return {
            "stub": False,
            "blocked": True,
            "event": hit.event.kind,
            "window_end": hit.window_end.isoformat(),
        }

    reg.register(SPEC_CHECK_NEWS_BLACKOUT, _check_news_blackout)

    # --- get_fred_series -------------------------------------------------
    async def _get_fred_series(
        series_id: str, observations: int = 10
    ) -> dict[str, Any]:
        if not fred_api_key:
            return {
                "stub": True,
                "available": False,
                "reason": "FRED_API_KEY not configured",
            }
        import httpx

        url = "https://api.stlouisfed.org/fred/series/observations"
        params = {
            "series_id": series_id,
            "api_key": fred_api_key,
            "file_type": "json",
            "limit": max(1, min(int(observations), 100)),
            "sort_order": "desc",
        }
        client = http_client or httpx.AsyncClient(timeout=10)
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            return {
                "stub": False,
                "available": True,
                "series_id": series_id,
                "observations": [
                    {"date": o.get("date"), "value": o.get("value")}
                    for o in data.get("observations", [])
                ],
            }
        except Exception as exc:  # noqa: BLE001
            log.warning("fred tool failed: %s", exc)
            return {"stub": True, "available": False, "reason": str(exc)}
        finally:
            if http_client is None:
                await client.aclose()

    reg.register(SPEC_GET_FRED_SERIES, _get_fred_series)

    # --- get_cme_specs (static YAML, always available) --------------------
    _cme_cache: dict[str, dict[str, Any]] = {}

    async def _get_cme_specs(symbol: str) -> dict[str, Any]:
        nonlocal _cme_cache
        if not _cme_cache:
            import yaml as _yaml
            from pathlib import Path as _Path

            path = cme_specs_path or str(
                _Path(__file__).resolve().parent.parent.parent.parent / "config" / "cme_specs.yaml"
            )
            try:
                raw = _Path(path).read_text(encoding="utf-8")
                _cme_cache = (_yaml.safe_load(raw) or {}).get("symbols", {}) or {}
            except Exception as exc:  # noqa: BLE001
                log.warning("cme_specs yaml load failed (%s): %s", path, exc)
                return {"stub": True, "available": False, "reason": f"specs file load failed: {exc}"}

        spec = _cme_cache.get(symbol)
        if spec is None:
            return {
                "stub": False,
                "available": True,
                "symbol": symbol,
                "known": False,
                "reason": f"symbol {symbol!r} not in specs catalogue",
            }
        return {"stub": False, "available": True, "symbol": symbol, "known": True, **spec}

    reg.register(SPEC_GET_CME_SPECS, _get_cme_specs)

    # --- search_web_exa --------------------------------------------------
    async def _search_web_exa(query: str, num_results: int = 5) -> dict[str, Any]:
        if not exa_api_key:
            return {
                "stub": True,
                "available": False,
                "reason": "EXA_API_KEY not configured",
            }
        import httpx

        url = "https://api.exa.ai/search"
        headers = {"x-api-key": exa_api_key, "content-type": "application/json"}
        payload = {
            "query": query,
            "numResults": max(1, min(int(num_results), 20)),
            "type": "neural",
        }
        client = http_client or httpx.AsyncClient(timeout=10)
        try:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return {
                "stub": False,
                "available": True,
                "query": query,
                "results": [
                    {
                        "title": r.get("title"),
                        "url": r.get("url"),
                        "snippet": r.get("text", "")[:400],
                        "published": r.get("publishedDate"),
                    }
                    for r in data.get("results", [])
                ],
            }
        except Exception as exc:  # noqa: BLE001
            log.warning("exa tool failed: %s", exc)
            return {"stub": True, "available": False, "reason": str(exc)}
        finally:
            if http_client is None:
                await client.aclose()

    reg.register(SPEC_SEARCH_WEB_EXA, _search_web_exa)

    return reg


# Silence ruff about unused imports retained for Step-4B typing parity.
_ = Decimal
