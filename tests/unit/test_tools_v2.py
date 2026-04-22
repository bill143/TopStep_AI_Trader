"""Tests for the new tools added in Step 4B-1 (FRED / CME / Exa + graceful degradation)."""

from __future__ import annotations

import pytest

from app.services.agents.tools import build_default_registry


@pytest.mark.asyncio
class TestNewTools:
    async def test_cme_specs_known_symbol(self):
        reg = build_default_registry()
        out = await reg.call("get_cme_specs", symbol="MES")
        assert out["available"] is True
        assert out["known"] is True
        assert out["symbol"] == "MES"
        assert "tick_value" in out

    async def test_cme_specs_unknown_symbol(self):
        reg = build_default_registry()
        out = await reg.call("get_cme_specs", symbol="ZZZ")
        assert out["available"] is True
        assert out["known"] is False

    async def test_fred_no_key_returns_unavailable(self):
        reg = build_default_registry(fred_api_key=None)
        out = await reg.call("get_fred_series", series_id="DGS10")
        assert out["available"] is False
        assert "FRED_API_KEY" in out["reason"]

    async def test_exa_no_key_returns_unavailable(self):
        reg = build_default_registry(exa_api_key=None)
        out = await reg.call("search_web_exa", query="FOMC minutes")
        assert out["available"] is False
        assert "EXA_API_KEY" in out["reason"]

    async def test_fred_with_stubbed_client(self):
        # Inject a fake async httpx client that returns a canned response.
        class _FakeResp:
            status_code = 200
            def raise_for_status(self): pass
            def json(self):
                return {"observations": [{"date": "2026-04-20", "value": "4.25"}]}

        class _FakeClient:
            async def get(self, url, params=None):
                return _FakeResp()
            async def aclose(self): pass

        reg = build_default_registry(fred_api_key="fake-key", http_client=_FakeClient())
        out = await reg.call("get_fred_series", series_id="DGS10", observations=1)
        assert out["available"] is True
        assert out["observations"][0]["value"] == "4.25"
