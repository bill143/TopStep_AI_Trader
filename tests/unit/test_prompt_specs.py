"""Smoke + structure tests for the 9 prompt specs.

Each spec must expose:
  * SYSTEM_PROMPT (non-empty string)
  * build_user_prompt(context) (callable)
  * OUTPUT_SCHEMA (Pydantic model)

We also verify that build_user_prompt runs to completion with a realistic
minimal context and that the rendered text references the requested symbol.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.services.agents.prompts import (
    bear_researcher,
    bull_researcher,
    fundamental_analyst,
    market_analyst,
    news_analyst,
    portfolio_manager,
    risk_manager,
    sentiment_analyst,
    trader,
)
from app.services.agents.prompts.types import (
    AnalystNote,
    DecisionIntent,
    ResearchArgument,
    RiskVerdict,
)


ALL_SINGLE_SPECS = (
    market_analyst,
    fundamental_analyst,
    news_analyst,
    sentiment_analyst,
    bull_researcher,
    bear_researcher,
    trader,
    portfolio_manager,
)


class TestSpecStructure:
    @pytest.mark.parametrize("mod", ALL_SINGLE_SPECS)
    def test_has_required_symbols(self, mod):
        assert isinstance(mod.SYSTEM_PROMPT, str) and len(mod.SYSTEM_PROMPT) > 100
        assert callable(mod.build_user_prompt)
        assert mod.OUTPUT_SCHEMA is not None

    def test_risk_manager_personas(self):
        assert set(risk_manager.PERSONA_SPECS.keys()) == {
            "lewis_conservative", "damian_balanced", "joe_aggressive"
        }
        for sys_prompt, builder in risk_manager.PERSONA_SPECS.values():
            assert isinstance(sys_prompt, str) and len(sys_prompt) > 50
            assert callable(builder)
        assert risk_manager.OUTPUT_SCHEMA is RiskVerdict


class TestBuildUserPrompts:
    def test_market_analyst_renders(self):
        out = market_analyst.build_user_prompt({
            "symbol": "MES",
            "timeframe_minutes": 5,
            "recent_bars": [
                {"bar_time": "2026-04-21T10:00:00Z", "open": 5000, "high": 5002,
                 "low": 4998, "close": 5001, "volume": 500}
            ],
            "indicators": {"rsi_14": 55.2, "atr_14": 2.1},
            "kronos_forecast": {"direction": "up", "confidence": 0.6, "horizon_bars": 10},
            "recent_memory": [{"summary": "prior MES breakout"}],
        })
        assert "MES" in out and "5 minute" in out and "rsi_14" in out

    def test_trader_renders(self):
        out = trader.build_user_prompt({
            "symbol": "NQ",
            "timeframe_minutes": 15,
            "analyst_notes": [
                {"role": "market_analyst", "bias": "bullish", "confidence": 0.7,
                 "summary": "trend-up", "caveats": []}
            ],
            "debate_transcript": [
                {"round_index": 0, "side": "bull", "conviction": 0.7, "thesis": "MACD flip"}
            ],
            "memory_hits": [],
            "account_state": {"phase": "combine", "tdd_headroom": 500},
        })
        assert "NQ" in out and "combine" in out

    def test_portfolio_manager_renders(self):
        out = portfolio_manager.build_user_prompt({
            "symbol": "MES",
            "timeframe_minutes": 1,
            "run_id": "abcd",
            "account_id": "efgh",
            "trader_proposal": {"direction": "long", "target_size_contracts": 1,
                                "confidence": 0.65, "stop_ticks": 8,
                                "take_profit_ticks": 16, "rationale": "setup ok",
                                "risk_flags": []},
            "risk_verdicts": [
                {"persona": "lewis_conservative", "vote": "approve_with_size_reduction",
                 "adjusted_size_contracts": 1, "concern": "vol elevated",
                 "cites_topstep_rule": ["tdd"]},
            ],
            "account_state": {"tdd_floor": 48000},
            "portfolio_state": {"open_positions": 0},
        })
        assert "Trader proposal" in out and "Risk verdicts" in out

    def test_risk_manager_renders_all_personas(self):
        ctx = {
            "symbol": "MES",
            "proposal": {"direction": "long", "target_size_contracts": 1,
                         "stop_ticks": 8, "take_profit_ticks": 16,
                         "confidence": 0.6, "rationale": "x"},
            "account_state": {"tdd_floor": 48000, "tdd_headroom": 400,
                              "mll_floor": 47000, "kill_switch_state": "armed",
                              "in_news_blackout": False},
        }
        for persona, (_sys, build) in risk_manager.PERSONA_SPECS.items():
            out = build(ctx)
            assert "direction=long" in out
            assert "Produce ONE RiskVerdict" in out


class TestOutputSchemas:
    def test_analyst_note_valid(self):
        n = AnalystNote(
            role="market_analyst",
            bias="bullish",
            confidence=Decimal("0.6"),
            key_observations=["RSI 55", "trend-up 20EMA"],
            supporting_signals={"macd": "bullish-hist"},
            caveats=["ATR elevated"],
            summary="Bull bias with caveat on vol.",
        )
        assert n.role == "market_analyst"

    def test_research_argument_valid(self):
        a = ResearchArgument(
            side="bull", round_index=0, thesis="t",
            supporting_points=["p1"],
            strongest_counterpoint_rebuttal="rebut",
            conviction=Decimal("0.55"),
        )
        assert a.side == "bull"

    def test_decision_intent_valid(self):
        d = DecisionIntent(
            direction="hold", confidence=Decimal("0.2"),
            target_size_contracts=0, stop_ticks=8, take_profit_ticks=16,
            rationale="no setup",
        )
        assert d.direction == "hold"


# Silence ruff on imports retained for test parity.
_ = datetime
_ = timezone
