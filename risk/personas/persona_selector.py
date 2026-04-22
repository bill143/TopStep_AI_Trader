# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Multi-persona risk framework (feature #5)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Persona selector - the public interface for resolving a risk profile.

A persona encodes a *risk personality*: how much capital to deploy per trade,
how many concurrent positions are allowed, how wide the stop lives as a
multiple of N (= ATR * tick_value), and how loose the entry filter is.

Selection rules (priority order):
  1. Operator override (e.g. ``select_persona(name="lewis")``)
  2. Phase-linked default in ``PersonaSelector(phase_defaults={...})``
  3. Global default: Damian (the balanced middle)
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AccountPhase = Literal["combine", "pa", "funded"]
PersonaName = Literal["lewis", "damian", "joe"]


class PersonaProfile(BaseModel):
    """Immutable risk profile describing how a persona behaves."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: PersonaName
    display_name: str
    description: str

    # Capital sizing
    dollar_risk_per_trade: Decimal = Field(gt=Decimal("0"))
    max_concurrent_positions: int = Field(gt=0)
    max_scale_ins: int = Field(ge=0)

    # Bracket geometry - expressed as multiples of N (ATR * tick_value).
    sl_multiple_of_n: Decimal = Field(gt=Decimal("0"))
    tp_multiple_of_n: Decimal = Field(gt=Decimal("0"))

    # Entry filters
    min_adx: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    min_confidence_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))

    # Daily appetite
    daily_loss_stop_dollars: Decimal = Field(gt=Decimal("0"))

    @field_validator("tp_multiple_of_n")
    @classmethod
    def _tp_gte_sl(cls, v: Decimal, info) -> Decimal:
        # R:R must be >= 1 - sanity check so we never ship a negative-EV default.
        sl = info.data.get("sl_multiple_of_n")
        if sl is not None and v < sl:
            raise ValueError(
                f"tp_multiple_of_n ({v}) must be >= sl_multiple_of_n ({sl})"
            )
        return v


class PersonaSelector:
    """Resolves the active PersonaProfile given account phase + optional override."""

    def __init__(
        self,
        profiles: dict[PersonaName, PersonaProfile],
        phase_defaults: dict[AccountPhase, PersonaName] | None = None,
        global_default: PersonaName = "damian",
    ) -> None:
        if global_default not in profiles:
            raise ValueError(f"global_default {global_default!r} missing from profiles")
        self._profiles = dict(profiles)
        self._phase_defaults = dict(phase_defaults or {})
        self._global_default = global_default

    def resolve(
        self,
        phase: AccountPhase | None = None,
        override: PersonaName | None = None,
    ) -> PersonaProfile:
        """Return the persona to use.

        Priority: explicit override > phase default > global default.
        """
        if override is not None:
            if override not in self._profiles:
                raise KeyError(f"Unknown persona override: {override!r}")
            return self._profiles[override]

        if phase is not None and phase in self._phase_defaults:
            return self._profiles[self._phase_defaults[phase]]

        return self._profiles[self._global_default]

    def get(self, name: PersonaName) -> PersonaProfile:
        if name not in self._profiles:
            raise KeyError(f"Unknown persona: {name!r}")
        return self._profiles[name]

    def list_names(self) -> tuple[PersonaName, ...]:
        return tuple(self._profiles.keys())


def _default_profiles() -> dict[PersonaName, PersonaProfile]:
    # Local imports avoid a circular dependency with the per-persona modules,
    # which each import PersonaProfile from this module.
    from risk.personas.damian_balanced import DAMIAN
    from risk.personas.joe_aggressive import JOE
    from risk.personas.lewis_conservative import LEWIS

    return {"lewis": LEWIS, "damian": DAMIAN, "joe": JOE}


def select_persona(
    phase: AccountPhase | None = None,
    override: PersonaName | None = None,
) -> PersonaProfile:
    """Module-level shortcut using the default persona set + phase mapping.

    Phase defaults:
      - combine -> lewis  (protect the TDD like your life depends on it)
      - pa      -> damian (balanced during evaluation)
      - funded  -> damian (balanced while cautious; operator can override to joe)
    """
    selector = PersonaSelector(
        profiles=_default_profiles(),
        phase_defaults={"combine": "lewis", "pa": "damian", "funded": "damian"},
    )
    return selector.resolve(phase=phase, override=override)


def list_personas() -> tuple[PersonaProfile, ...]:
    return tuple(_default_profiles().values())
