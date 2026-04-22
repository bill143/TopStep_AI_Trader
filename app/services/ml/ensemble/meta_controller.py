"""Ensemble meta-controller — weighted fusion of 4 signal sources.

Sources:
  * agent_graph   — the LLM debate's final AgentDecision
  * drl_agent     — FinRL DRL action vector (Step 4B-2 wires training)
  * kronos        — Kronos forecast direction + confidence
  * rule_strategy — rule-based strategy signal (Step 1 style)

Output:
  * Unified direction (long / short / hold)
  * Unified confidence 0–100 (maps to sizing tier)
  * ``source_weights`` dict persisted on the AgentDecision row

Sizing tiers (mission spec):
  <60    → reject (HOLD)
  60–80  → 1 contract
  80–95  → normal size (caller-provided default)
  95+    → leaned size (1.5× normal, still TopStep-capped by risk gate)

Per-account-phase weights (sums to 1.0 within each phase):
  combine : agent 0.50 | drl 0.20 | kronos 0.20 | rule 0.10
  pa      : agent 0.45 | drl 0.25 | kronos 0.20 | rule 0.10
  funded  : agent 0.40 | drl 0.30 | kronos 0.20 | rule 0.10

Rationale: Combine phase emphasises agent (LLM reasoning) because the
operator is still tuning the DRL. Funded shifts weight toward DRL as its
paper-track record builds.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


log = logging.getLogger(__name__)


Direction = Literal["long", "short", "hold"]
AccountPhase = Literal["combine", "pa", "funded"]


# --------------------------------------------------------------------------
# Phase-aware weights
# --------------------------------------------------------------------------


PHASE_WEIGHTS: dict[AccountPhase, dict[str, float]] = {
    "combine": {"agent": 0.50, "drl": 0.20, "kronos": 0.20, "rule": 0.10},
    "pa": {"agent": 0.45, "drl": 0.25, "kronos": 0.20, "rule": 0.10},
    "funded": {"agent": 0.40, "drl": 0.30, "kronos": 0.20, "rule": 0.10},
}


# --------------------------------------------------------------------------
# Input / output types
# --------------------------------------------------------------------------


class SourceSignal(BaseModel):
    """A single source's opinion on a symbol."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["agent", "drl", "kronos", "rule"]
    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    size_hint: int = Field(ge=0, le=50, default=0)
    """Suggested contract count — fusion may override."""
    available: bool = True
    """``False`` when a source produced no signal (e.g. Kronos not configured)."""
    meta: dict[str, Any] = Field(default_factory=dict)


class EnsembleInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    account_id: UUID
    symbol: str
    timeframe_minutes: int
    phase: AccountPhase
    default_size_contracts: int = Field(ge=1, le=50)
    signals: list[SourceSignal]


class EnsembleDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    account_id: UUID
    symbol: str
    direction: Direction
    confidence_100: float = Field(ge=0.0, le=100.0)
    tier: Literal["reject", "one_contract", "normal", "leaned"]
    size_contracts: int = Field(ge=0, le=75)
    rationale: str = Field(min_length=1, max_length=2000)
    source_weights: dict[str, float] = Field(default_factory=dict)
    source_votes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    emitted_at: datetime


# --------------------------------------------------------------------------
# Meta-controller
# --------------------------------------------------------------------------


@dataclass
class MetaControllerConfig:
    reject_below_100: float = 60.0
    one_contract_below_100: float = 80.0
    leaned_at_or_above_100: float = 95.0
    leaned_size_multiplier: float = 1.5
    leaned_size_ceiling: int = 10
    """TopStep-style absolute cap on leaned size; the risk gate caps further if needed."""


class MetaController:
    """Weighted-direction fusion + tier-based sizing.

    Direction voting:
      Each available source contributes ``weight * confidence * direction_score``
      where direction_score is +1 long, -1 short, 0 hold. Final sign picks
      direction; magnitude feeds the confidence_100 score (0..100).
    """

    def __init__(self, config: MetaControllerConfig | None = None) -> None:
        self._cfg = config or MetaControllerConfig()

    def fuse(self, inputs: EnsembleInputs) -> EnsembleDecision:
        phase_weights = PHASE_WEIGHTS[inputs.phase]
        used_weights: dict[str, float] = {}
        votes: dict[str, dict[str, Any]] = {}

        signed_sum = 0.0
        total_applied_weight = 0.0

        for signal in inputs.signals:
            if not signal.available:
                votes[signal.source] = {"available": False}
                continue
            w = phase_weights.get(signal.source, 0.0)
            if w == 0.0:
                continue
            dir_score = 1.0 if signal.direction == "long" else -1.0 if signal.direction == "short" else 0.0
            signed_sum += w * signal.confidence * dir_score
            total_applied_weight += w
            used_weights[signal.source] = w
            votes[signal.source] = {
                "available": True,
                "direction": signal.direction,
                "confidence": signal.confidence,
                "weight": w,
            }

        if total_applied_weight == 0.0:
            return _reject_decision(
                inputs, reason="no available signals", source_votes=votes, used_weights=used_weights
            )

        # Normalise the applied weights so partial availability still maps to [0,1].
        normalised = signed_sum / total_applied_weight
        magnitude = abs(normalised)  # 0..1
        confidence_100 = round(magnitude * 100.0, 2)

        direction: Direction
        if confidence_100 < self._cfg.reject_below_100:
            direction = "hold"
        elif normalised > 0:
            direction = "long"
        elif normalised < 0:
            direction = "short"
        else:
            direction = "hold"

        tier: Literal["reject", "one_contract", "normal", "leaned"]
        size: int
        if direction == "hold" or confidence_100 < self._cfg.reject_below_100:
            tier, size = "reject", 0
        elif confidence_100 < self._cfg.one_contract_below_100:
            tier, size = "one_contract", 1
        elif confidence_100 < self._cfg.leaned_at_or_above_100:
            tier, size = "normal", int(inputs.default_size_contracts)
        else:
            leaned = int(round(inputs.default_size_contracts * self._cfg.leaned_size_multiplier))
            tier, size = "leaned", min(leaned, self._cfg.leaned_size_ceiling)

        rationale = _build_rationale(direction, confidence_100, tier, votes, used_weights, inputs.phase)

        return EnsembleDecision(
            run_id=inputs.run_id,
            account_id=inputs.account_id,
            symbol=inputs.symbol,
            direction=direction,
            confidence_100=confidence_100,
            tier=tier,
            size_contracts=size,
            rationale=rationale,
            source_weights=used_weights,
            source_votes=votes,
            emitted_at=datetime.now(timezone.utc),
        )


def _reject_decision(
    inputs: EnsembleInputs,
    *,
    reason: str,
    source_votes: dict[str, dict[str, Any]],
    used_weights: dict[str, float],
) -> EnsembleDecision:
    return EnsembleDecision(
        run_id=inputs.run_id,
        account_id=inputs.account_id,
        symbol=inputs.symbol,
        direction="hold",
        confidence_100=0.0,
        tier="reject",
        size_contracts=0,
        rationale=f"ensemble rejected: {reason}",
        source_weights=used_weights,
        source_votes=source_votes,
        emitted_at=datetime.now(timezone.utc),
    )


def _build_rationale(
    direction: Direction,
    confidence_100: float,
    tier: str,
    votes: dict[str, dict[str, Any]],
    used_weights: dict[str, float],
    phase: AccountPhase,
) -> str:
    parts = [
        f"phase={phase}",
        f"direction={direction}",
        f"confidence={confidence_100:.2f}/100",
        f"tier={tier}",
    ]
    for src in ("agent", "drl", "kronos", "rule"):
        v = votes.get(src, {})
        if not v.get("available"):
            parts.append(f"{src}=unavailable")
        else:
            parts.append(
                f"{src}[w={used_weights.get(src, 0):.2f}]="
                f"{v.get('direction')}@{v.get('confidence', 0):.2f}"
            )
    return " | ".join(parts)


__all__ = [
    "Direction",
    "EnsembleDecision",
    "EnsembleInputs",
    "MetaController",
    "MetaControllerConfig",
    "PHASE_WEIGHTS",
    "SourceSignal",
]


# Silence unused import in static analysis
_ = field
_ = Decimal
