# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Claude Haiku strategy/backtest reviewer (feature #9)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for StrategyReviewer + BacktestReviewer.

All tests inject a fake Anthropic client. Zero network calls.
"""

from __future__ import annotations

import os
from decimal import Decimal
from types import SimpleNamespace

import pytest

from ml.reviewer import (
    BacktestMetrics,
    BacktestReviewer,
    ReviewResult,
    StrategyReviewer,
)
from ml.reviewer.strategy_reviewer import (
    DEFAULT_MODEL,
    DEFAULT_OPUS_MODEL,
    RiskFlag,
)


class FakeClient:
    """Fake Anthropic client returning scripted responses."""

    def __init__(self, responses: list[str]):
        self._queue = list(responses)
        self.calls: list[dict] = []

    def create_message(self, *, model, system, user, max_tokens, temperature):
        self.calls.append(
            dict(
                model=model,
                system=system,
                user=user,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        )
        if not self._queue:
            raise RuntimeError("scripted responses exhausted")
        text = self._queue.pop(0)
        return SimpleNamespace(content=[SimpleNamespace(text=text)])


GOOD_JSON = """\
{
  "strengths": ["Clear ATR-based stops", "TDD-aware sizing"],
  "weaknesses": ["No news-blackout guard"],
  "risk_flags": [
    {"severity": "medium", "category": "drawdown",
     "description": "Max DD approaches TDD threshold"}
  ],
  "suggested_changes": ["Add news-blackout windows around CPI/FOMC"]
}
"""

FENCED_JSON = f"```json\n{GOOD_JSON}\n```"
GARBAGE = "the model said something unparseable"


class TestStrategyReviewerBasics:
    def test_rejects_call_with_no_client_and_no_env(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        r = StrategyReviewer()
        with pytest.raises(RuntimeError):
            r.review_strategy("print('hi')")

    def test_with_env_but_no_client_also_raises(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        r = StrategyReviewer()
        with pytest.raises(RuntimeError):
            r.review_strategy("print('hi')")

    def test_happy_path_parses_json(self):
        r = StrategyReviewer(client=FakeClient([GOOD_JSON]))
        result = r.review_strategy("def run(): ...")
        assert isinstance(result, ReviewResult)
        assert result.model == DEFAULT_MODEL
        assert result.parse_error is None
        assert len(result.strengths) == 2
        assert len(result.weaknesses) == 1
        assert len(result.risk_flags) == 1
        assert result.risk_flags[0].severity == "medium"
        assert result.risk_flags[0].category == "drawdown"
        assert len(result.suggested_changes) == 1

    def test_fenced_json_parsed(self):
        r = StrategyReviewer(client=FakeClient([FENCED_JSON]))
        result = r.review_strategy("def run(): ...")
        assert result.parse_error is None
        assert len(result.strengths) == 2

    def test_garbage_response_captured(self):
        r = StrategyReviewer(client=FakeClient([GARBAGE]))
        result = r.review_strategy("def run(): ...")
        assert result.parse_error is not None
        assert result.raw_text == GARBAGE

    def test_invalid_risk_flag_shape_captured(self):
        bad = '{"risk_flags":[{"severity":"extreme","category":"drawdown","description":"x"}]}'
        r = StrategyReviewer(client=FakeClient([bad]))
        result = r.review_strategy("def run(): ...")
        assert result.parse_error is not None

    def test_model_override_opus(self):
        client = FakeClient([GOOD_JSON])
        r = StrategyReviewer(client=client)
        r.review_strategy("def run(): ...", model="opus")
        assert client.calls[0]["model"] == DEFAULT_OPUS_MODEL

    def test_default_model_haiku(self):
        client = FakeClient([GOOD_JSON])
        r = StrategyReviewer(client=client)
        r.review_strategy("def run(): ...")
        assert client.calls[0]["model"] == DEFAULT_MODEL

    def test_system_prompt_mentions_topstep(self):
        client = FakeClient([GOOD_JSON])
        r = StrategyReviewer(client=client)
        r.review_strategy("def run(): ...")
        assert "TopStep" in client.calls[0]["system"]

    def test_non_dict_json_captured(self):
        r = StrategyReviewer(client=FakeClient(["[1,2,3]"]))
        result = r.review_strategy("def run(): ...")
        assert result.parse_error is not None

    def test_response_shape_fallback(self):
        """If the client returns something without .content, we still capture text."""

        class OddClient:
            def create_message(self, **_):
                return "plain string response"

        r = StrategyReviewer(client=OddClient())
        result = r.review_strategy("def run(): ...")
        # _extract_text fallback uses str(response), which is not JSON.
        assert result.parse_error is not None


class TestBacktestReviewer:
    def _rows(self) -> list[BacktestMetrics]:
        return [
            BacktestMetrics(
                run_id="r1", persona="lewis", symbol="MES", timeframe_minutes=5,
                total_pnl=Decimal("500"), max_drawdown=Decimal("-150"),
                sharpe=Decimal("1.4"), win_rate=Decimal("0.55"), trade_count=42,
            ),
            BacktestMetrics(
                run_id="r2", persona="joe", symbol="MNQ", timeframe_minutes=1,
                total_pnl=Decimal("2000"), max_drawdown=Decimal("-800"),
                sharpe=Decimal("0.9"), win_rate=Decimal("0.48"), trade_count=200,
            ),
        ]

    def test_forces_haiku(self):
        client = FakeClient([GOOD_JSON])
        r = BacktestReviewer(client=client)
        r.review_results(self._rows())
        assert client.calls[0]["model"] == DEFAULT_MODEL

    def test_empty_rows_rejected(self):
        client = FakeClient([GOOD_JSON])
        r = BacktestReviewer(client=client)
        with pytest.raises(ValueError):
            r.review_results([])

    def test_payload_contains_all_runs(self):
        client = FakeClient([GOOD_JSON])
        r = BacktestReviewer(client=client)
        r.review_results(self._rows())
        user_msg = client.calls[0]["user"]
        assert "MES" in user_msg
        assert "MNQ" in user_msg

    def test_invalid_backtest_metrics_rejected(self):
        with pytest.raises(Exception):
            BacktestMetrics(
                run_id="r1", persona="x", symbol="MES",
                timeframe_minutes=5, total_pnl=Decimal("0"),
                max_drawdown=Decimal("0"), trade_count=-1,  # invalid
            )

    def test_happy_path_returns_review(self):
        client = FakeClient([GOOD_JSON])
        r = BacktestReviewer(client=client)
        result = r.review_results(self._rows())
        assert result.parse_error is None
        assert len(result.risk_flags) == 1

    def test_garbage_response_captured(self):
        client = FakeClient([GARBAGE])
        r = BacktestReviewer(client=client)
        result = r.review_results(self._rows())
        assert result.parse_error is not None


class TestRiskFlagModel:
    def test_valid_flag(self):
        rf = RiskFlag(severity="high", category="sizing", description="oversize")
        assert rf.severity == "high"

    def test_invalid_severity(self):
        with pytest.raises(Exception):
            RiskFlag(severity="extreme", category="sizing", description="x")

    def test_invalid_category(self):
        with pytest.raises(Exception):
            RiskFlag(severity="low", category="made-up", description="x")
