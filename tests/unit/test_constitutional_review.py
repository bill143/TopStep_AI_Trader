"""Constitutional review tests — principle loading, verdict happy + block paths."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import BaseModel

from app.contracts.orders import OrderIntent
from app.services.agents.constitutional_review import (
    ConstitutionalReviewer,
    ConstitutionalVerdict,
    PrincipleViolation,
    load_principles,
)
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    LLMResponse,
    StructuredOutputError,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PRINCIPLES_PATH = PROJECT_ROOT / "config" / "trading_principles.yaml"


def _intent() -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol="MES",
        direction="long",
        contracts=1,
        entry_price=Decimal("5000"),
        stop_ticks=8,
        take_profit_ticks=16,
        source="agent",
        emitted_at=datetime.now(timezone.utc),
    )


class _FakeClient:
    name = "anthropic"

    def __init__(self, response: str | Exception) -> None:
        self._response = response
        self.calls = 0

    async def acomplete(self, *, system, user, model, max_tokens, temperature) -> LLMResponse:
        self.calls += 1
        if isinstance(self._response, Exception):
            raise self._response
        return LLMResponse(
            text=self._response, provider="anthropic", model=model,
            input_tokens=1, output_tokens=1,
        )


class TestLoadPrinciples:
    def test_loads_shipped_file(self):
        principles = load_principles(PRINCIPLES_PATH)
        assert len(principles) >= 5
        ids = {p.id for p in principles}
        assert "no_trading_through_scheduled_fomc" in ids

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_principles(tmp_path / "nope.yaml")


@pytest.mark.asyncio
class TestConstitutionalReviewer:
    async def test_approved_path(self):
        raw = '{"approved": true, "violations": [], "notes": ""}'
        router = HardenedLLMRouter(primary=_FakeClient(raw))
        reviewer = ConstitutionalReviewer(
            router=router, model="claude-opus-4-7",
            principles_path=PRINCIPLES_PATH,
        )
        record = await reviewer.review(_intent(), context={"phase": "combine"})
        assert record.verdict.approved is True
        assert record.verdict.violations == []

    async def test_blocked_path(self):
        raw = (
            '{"approved": false, "violations": ['
            '{"principle_id": "no_trading_through_scheduled_fomc",'
            ' "severity": "hard_block",'
            ' "reasoning": "FOMC blackout active for MES"}'
            '], "notes": "blackout verified"}'
        )
        router = HardenedLLMRouter(primary=_FakeClient(raw))
        reviewer = ConstitutionalReviewer(
            router=router, model="claude-opus-4-7",
            principles_path=PRINCIPLES_PATH,
        )
        record = await reviewer.review(_intent(), context={"in_blackout": True})
        assert record.verdict.approved is False
        assert record.verdict.violations[0].principle_id == "no_trading_through_scheduled_fomc"

    async def test_parse_failure_defaults_to_block(self):
        # Non-JSON response all 6 retries (primary 3 + no fallback)
        router = HardenedLLMRouter(primary=_FakeClient("Here is my answer: hello"))
        reviewer = ConstitutionalReviewer(
            router=router, model="claude-opus-4-7",
            principles_path=PRINCIPLES_PATH,
        )
        record = await reviewer.review(_intent())
        assert record.verdict.approved is False
        assert record.verdict.violations[0].principle_id == "llm_parse_failure"


class TestVerdictSchema:
    def test_verdict_with_violations(self):
        v = ConstitutionalVerdict(
            approved=False,
            violations=[
                PrincipleViolation(
                    principle_id="no_revenge_trading",
                    severity="hard_block",
                    reasoning="Two prior losers today",
                )
            ],
            notes="ok",
        )
        assert v.approved is False
        assert len(v.violations) == 1
