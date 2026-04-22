"""Unit tests for HardenedLLMRouter — retry, backoff, failover, budget, PII scrub."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import BaseModel, ConfigDict

from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    LLMResponse,
    LLMUnavailableError,
    RunBudget,
    StructuredOutputError,
    TokenBudgetExceeded,
    scrub_pii,
)


class _FakeAsyncClient:
    def __init__(self, name: str, responses: list) -> None:
        self.name = name
        self._responses = list(responses)
        self.calls = 0

    async def acomplete(
        self, *, system: str, user: str, model: str, max_tokens: int, temperature: float
    ) -> LLMResponse:
        self.calls += 1
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return LLMResponse(
            text=nxt,
            provider=self.name,
            model=model,
            input_tokens=len(system) + len(user),
            output_tokens=len(nxt),
        )


class _SampleSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    side: str
    value: int


@pytest.mark.asyncio
class TestHardenedRouter:
    async def test_primary_happy_path(self):
        primary = _FakeAsyncClient("anthropic", ["hello world"])
        r = HardenedLLMRouter(primary=primary)
        resp = await r.acomplete(system="s", user="u", model="claude-opus-4-7")
        assert resp.text == "hello world"
        assert primary.calls == 1

    async def test_retry_then_succeeds_same_provider(self):
        primary = _FakeAsyncClient(
            "anthropic", [RuntimeError("transient 5xx"), "second attempt ok"]
        )
        r = HardenedLLMRouter(primary=primary)
        resp = await r.acomplete(system="s", user="u", model="claude")
        assert resp.text == "second attempt ok"
        assert primary.calls == 2

    async def test_failover_to_fallback(self):
        primary = _FakeAsyncClient(
            "anthropic", [RuntimeError("err"), RuntimeError("err"), RuntimeError("err")]
        )
        fallback = _FakeAsyncClient("openai", ["fallback ok"])
        r = HardenedLLMRouter(primary=primary, fallback=fallback)
        resp = await r.acomplete(system="s", user="u", model="m")
        assert resp.provider == "openai"
        assert primary.calls == 3
        assert fallback.calls == 1

    async def test_all_fail_raises(self):
        primary = _FakeAsyncClient("anthropic", [RuntimeError("x")] * 3)
        fallback = _FakeAsyncClient("openai", [RuntimeError("y")] * 3)
        r = HardenedLLMRouter(primary=primary, fallback=fallback)
        with pytest.raises(LLMUnavailableError):
            await r.acomplete(system="s", user="u", model="m")

    async def test_budget_exceeded_pre_call(self):
        primary = _FakeAsyncClient("anthropic", ["x"])
        r = HardenedLLMRouter(primary=primary)
        budget = RunBudget(limit=1)
        budget.charge(input_tokens=1, output_tokens=1)  # already over
        with pytest.raises(TokenBudgetExceeded):
            await r.acomplete(system="s", user="u", model="m", budget=budget)

    async def test_budget_accrues_after_success(self):
        primary = _FakeAsyncClient("anthropic", ["ok"])
        r = HardenedLLMRouter(primary=primary)
        budget = RunBudget(limit=1_000_000)
        await r.acomplete(system="s", user="u", model="m", budget=budget)
        assert budget.used_total > 0

    async def test_structured_output_happy(self):
        raw = '{"side": "bull", "value": 42}'
        primary = _FakeAsyncClient("anthropic", [raw])
        r = HardenedLLMRouter(primary=primary)
        out = await r.acomplete_structured(
            system="s", user="u", model="m", schema=_SampleSchema
        )
        assert out.side == "bull" and out.value == 42

    async def test_structured_output_strips_codefence(self):
        raw = "```json\n{\"side\": \"bear\", \"value\": 7}\n```"
        primary = _FakeAsyncClient("anthropic", [raw])
        r = HardenedLLMRouter(primary=primary)
        out = await r.acomplete_structured(
            system="s", user="u", model="m", schema=_SampleSchema
        )
        assert out.side == "bear" and out.value == 7

    async def test_structured_output_non_json_raises(self):
        primary = _FakeAsyncClient("anthropic", ["Here is my answer: hello"] * 3)
        r = HardenedLLMRouter(primary=primary)
        with pytest.raises(StructuredOutputError):
            await r.acomplete_structured(
                system="s", user="u", model="m", schema=_SampleSchema
            )

    async def test_structured_output_bad_schema_raises(self):
        primary = _FakeAsyncClient("anthropic", ['{"wrong": "keys"}'] * 3)
        r = HardenedLLMRouter(primary=primary)
        with pytest.raises(StructuredOutputError):
            await r.acomplete_structured(
                system="s", user="u", model="m", schema=_SampleSchema
            )


class TestPiiScrub:
    def test_email_redacted(self):
        assert "<email>" in scrub_pii("contact alice@example.com please")

    def test_bearer_redacted(self):
        # Both "Authorization=..." regex AND the bearer-specific regex cover this
        # path; either way the actual token must not appear in the scrubbed output.
        scrubbed = scrub_pii("Authorization: Bearer abc.def.ghi")
        assert "<redacted>" in scrubbed
        # Isolated bearer token (no "Authorization:" prefix) hits the bearer regex.
        assert "bearer <redacted>" in scrub_pii("received bearer abc.def.ghi yesterday")

    def test_api_key_redacted(self):
        out = scrub_pii("api_key=secret-value-123 other stuff")
        assert "<redacted>" in out


# silence ruff on unused import retained for parity
_ = Decimal
