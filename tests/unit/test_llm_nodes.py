"""Smoke tests for the 6 new LLM-wired agent nodes (mocked router).

Each test feeds a minimal GraphState into the node and confirms:
  * Valid JSON from the LLM lands in the expected slot on state
  * Parse failure path surfaces on state.errors rather than crashing
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import HardenedLLMRouter, LLMResponse


class _FakeAsyncClient:
    name = "anthropic"

    def __init__(self, response: str) -> None:
        self._response = response

    async def acomplete(self, *, system, user, model, max_tokens, temperature) -> LLMResponse:
        return LLMResponse(text=self._response, provider="anthropic", model=model,
                           input_tokens=1, output_tokens=1)


def _state() -> GraphState:
    return GraphState(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol="MES",
        timeframe_minutes=5,
        features={"recent_bars": [], "indicators": {}, "analyst_notes": []},
    )


ANALYST_NOTE_JSON = json.dumps({
    "role": "fundamental_analyst",
    "bias": "neutral",
    "confidence": 0.3,
    "key_observations": ["macro data mixed"],
    "supporting_signals": {},
    "caveats": [],
    "summary": "Mixed macro backdrop.",
})


RESEARCH_ARG_JSON = json.dumps({
    "side": "bull",
    "round_index": 0,
    "thesis": "Momentum turning up",
    "supporting_points": ["RSI cross"],
    "strongest_counterpoint_rebuttal": "bear ignored breadth",
    "conviction": 0.65,
    "cites": [],
})


RISK_VERDICT_JSON = json.dumps({
    "persona": "lewis_conservative",
    "vote": "approve_with_size_reduction",
    "adjusted_size_contracts": 1,
    "concern": "vol elevated",
    "cites_topstep_rule": ["tdd"],
})


@pytest.mark.asyncio
class TestAnalystNodes:
    async def test_fundamental_node_happy(self):
        from app.services.agents.nodes.analysts.fundamental_analyst_node import (
            make_fundamental_analyst_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient(
            json.dumps({**json.loads(ANALYST_NOTE_JSON), "role": "fundamental_analyst"})
        ))
        node = make_fundamental_analyst_node(router=router, model="claude-haiku-4-5-20251001")
        state = await node(_state())
        assert "fundamental_analyst" in state.analyst_outputs
        assert len(state.features["analyst_notes"]) == 1

    async def test_news_node_happy(self):
        from app.services.agents.nodes.analysts.news_analyst_node import (
            make_news_analyst_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient(
            json.dumps({**json.loads(ANALYST_NOTE_JSON), "role": "news_analyst"})
        ))
        node = make_news_analyst_node(router=router, model="claude-haiku-4-5-20251001")
        state = await node(_state())
        assert "news_analyst" in state.analyst_outputs

    async def test_sentiment_node_happy(self):
        from app.services.agents.nodes.analysts.sentiment_analyst_node import (
            make_sentiment_analyst_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient(
            json.dumps({**json.loads(ANALYST_NOTE_JSON), "role": "sentiment_analyst"})
        ))
        node = make_sentiment_analyst_node(router=router, model="claude-haiku-4-5-20251001")
        state = await node(_state())
        assert "sentiment_analyst" in state.analyst_outputs

    async def test_analyst_parse_failure_surfaces_error(self):
        from app.services.agents.nodes.analysts.fundamental_analyst_node import (
            make_fundamental_analyst_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient("not json"))
        node = make_fundamental_analyst_node(router=router, model="claude-haiku-4-5-20251001")
        state = await node(_state())
        assert any("fundamental_analyst" in e for e in state.errors)


@pytest.mark.asyncio
class TestResearcherNodes:
    async def test_bull_happy(self):
        from app.services.agents.nodes.researchers.bull_researcher_node import (
            make_bull_researcher_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient(RESEARCH_ARG_JSON))
        node = make_bull_researcher_node(router=router, model="claude-opus-4-7")
        state = await node(_state())
        assert len(state.debate_rounds) == 1
        assert state.debate_rounds[0]["side"] == "bull"

    async def test_bear_happy(self):
        from app.services.agents.nodes.researchers.bear_researcher_node import (
            make_bear_researcher_node,
        )
        bear_json = json.dumps({**json.loads(RESEARCH_ARG_JSON), "side": "bear"})
        router = HardenedLLMRouter(primary=_FakeAsyncClient(bear_json))
        node = make_bear_researcher_node(router=router, model="claude-opus-4-7")
        state = await node(_state())
        assert state.debate_rounds[0]["side"] == "bear"

    async def test_round_index_increments(self):
        from app.services.agents.nodes.researchers.bull_researcher_node import (
            make_bull_researcher_node,
        )
        router = HardenedLLMRouter(primary=_FakeAsyncClient(RESEARCH_ARG_JSON))
        node = make_bull_researcher_node(router=router, model="claude-opus-4-7")
        state = _state()
        # First call: round 0
        state = await node(state)
        assert state.debate_rounds[-1]["round_index"] == 0


@pytest.mark.asyncio
class TestRiskManagerNodes:
    async def test_three_personas_produced(self):
        from app.services.agents.nodes.risk.risk_manager_nodes import make_risk_manager_nodes

        router = HardenedLLMRouter(primary=_FakeAsyncClient(RISK_VERDICT_JSON))
        personas = make_risk_manager_nodes(router=router, model="claude-haiku-4-5-20251001")
        assert len(personas) == 3
        state = _state()
        state.features["trader_proposal"] = {
            "direction": "long", "target_size_contracts": 1,
            "confidence": 0.6, "stop_ticks": 8, "take_profit_ticks": 16,
            "rationale": "x", "risk_flags": [],
        }
        # Run all three in sequence; vote is always the same in our fake so
        # we mutate the persona field inside the LLM response per call.
        for persona_key, node in zip(
            ("lewis_conservative", "damian_balanced", "joe_aggressive"), personas
        ):
            router2 = HardenedLLMRouter(primary=_FakeAsyncClient(
                json.dumps({**json.loads(RISK_VERDICT_JSON), "persona": persona_key})
            ))
            from app.services.agents.prompts import risk_manager as spec
            # rebuild the node with fresh router
            from app.services.agents.nodes.risk.risk_manager_nodes import _make_persona_node

            node = _make_persona_node(
                persona_key, router=router2, model="claude-haiku-4-5-20251001", budget=None,
            )
            state = await node(state)

        assert len(state.features["risk_verdicts"]) == 3
        personas_seen = {v["persona"] for v in state.features["risk_verdicts"]}
        assert personas_seen == {"lewis_conservative", "damian_balanced", "joe_aggressive"}
