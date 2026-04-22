"""Agent service - multi-agent LLM reasoning + decision layer.

Inspired by enescingoz/TradingAgents (Apache-2.0) - see
`_extraction_reports/15_enescingoz_inventory.md` and `16_enescingoz_elite_features.md`.
Our implementation is a clean-room re-shape that plugs into our contract
boundary: every graph run emits exactly one ``AgentDecision``.
"""

from app.services.agents.graph import AgentGraph, AgentGraphResult
from app.services.agents.llm_router import LLMRouter, LLMUnavailableError

__all__ = ["AgentGraph", "AgentGraphResult", "LLMRouter", "LLMUnavailableError"]
