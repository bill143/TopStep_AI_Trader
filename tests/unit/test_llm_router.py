# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - LLM router tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""LLM router tests."""

from __future__ import annotations

import pytest

from app.services.agents.llm_router import LLMRouter, LLMUnavailableError


class FakeClient:
    def __init__(self, name: str, response: str | Exception):
        self.name = name
        self._response = response
        self.calls = 0

    def complete(self, *, system: str, user: str, model: str, max_tokens: int, temperature: float) -> str:
        self.calls += 1
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


class TestRouter:
    def test_primary_happy_path(self):
        primary = FakeClient("anthropic", "hello")
        router = LLMRouter(primary=primary)
        result = router.complete(system="s", user="u", model="claude")
        assert result == "hello"
        assert primary.calls == 1
        assert router.last_attempts[0].succeeded

    def test_fallback_used_on_primary_failure(self):
        primary = FakeClient("anthropic", RuntimeError("5xx"))
        fallback = FakeClient("openai", "fallback text")
        router = LLMRouter(primary=primary, fallback=fallback)
        result = router.complete(system="s", user="u", model="m")
        assert result == "fallback text"
        assert primary.calls == 1
        assert fallback.calls == 1
        assert [a.succeeded for a in router.last_attempts] == [False, True]

    def test_all_fail_raises(self):
        primary = FakeClient("anthropic", RuntimeError("boom"))
        fallback = FakeClient("openai", RuntimeError("also boom"))
        router = LLMRouter(primary=primary, fallback=fallback)
        with pytest.raises(LLMUnavailableError):
            router.complete(system="s", user="u", model="m")
        assert len(router.last_attempts) == 2

    def test_no_providers_raises(self):
        router = LLMRouter(primary=None, fallback=None)
        with pytest.raises(LLMUnavailableError):
            router.complete(system="s", user="u", model="m")

    def test_only_fallback(self):
        fallback = FakeClient("openai", "solo")
        router = LLMRouter(primary=None, fallback=fallback)
        assert router.complete(system="s", user="u", model="m") == "solo"

    def test_attempts_cleared_across_calls(self):
        primary = FakeClient("anthropic", "first")
        router = LLMRouter(primary=primary)
        router.complete(system="s", user="u", model="m")
        router.complete(system="s2", user="u2", model="m")
        assert len(router.last_attempts) == 1  # only last call's attempts
