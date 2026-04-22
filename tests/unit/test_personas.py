# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Multi-persona risk framework (feature #5)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the persona framework."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from risk.personas import (
    DAMIAN,
    JOE,
    LEWIS,
    PersonaProfile,
    PersonaSelector,
    list_personas,
    select_persona,
)


class TestProfileBuiltins:
    def test_lewis_is_most_conservative(self):
        assert LEWIS.dollar_risk_per_trade < DAMIAN.dollar_risk_per_trade < JOE.dollar_risk_per_trade

    def test_lewis_highest_entry_bar(self):
        assert LEWIS.min_confidence_pct >= DAMIAN.min_confidence_pct >= JOE.min_confidence_pct
        assert LEWIS.min_adx >= DAMIAN.min_adx >= JOE.min_adx

    def test_lewis_widest_stops(self):
        assert LEWIS.sl_multiple_of_n >= DAMIAN.sl_multiple_of_n >= JOE.sl_multiple_of_n

    def test_all_profiles_enforce_rr_ge_one(self):
        for p in (LEWIS, DAMIAN, JOE):
            assert p.tp_multiple_of_n >= p.sl_multiple_of_n

    def test_profiles_are_frozen(self):
        with pytest.raises(ValidationError):
            LEWIS.dollar_risk_per_trade = Decimal("999")  # type: ignore[misc]


class TestProfileValidation:
    def test_rejects_negative_risk(self):
        with pytest.raises(ValidationError):
            PersonaProfile(
                name="damian",
                display_name="bad",
                description="bad",
                dollar_risk_per_trade=Decimal("-1"),
                max_concurrent_positions=1,
                max_scale_ins=0,
                sl_multiple_of_n=Decimal("1"),
                tp_multiple_of_n=Decimal("2"),
                min_adx=Decimal("10"),
                min_confidence_pct=Decimal("50"),
                daily_loss_stop_dollars=Decimal("100"),
            )

    def test_tp_less_than_sl_rejected(self):
        with pytest.raises(ValidationError):
            PersonaProfile(
                name="damian",
                display_name="bad R:R",
                description="bad",
                dollar_risk_per_trade=Decimal("100"),
                max_concurrent_positions=1,
                max_scale_ins=0,
                sl_multiple_of_n=Decimal("2"),
                tp_multiple_of_n=Decimal("1"),  # 1:0.5 R:R - rejected
                min_adx=Decimal("10"),
                min_confidence_pct=Decimal("50"),
                daily_loss_stop_dollars=Decimal("100"),
            )

    def test_confidence_over_100_rejected(self):
        with pytest.raises(ValidationError):
            PersonaProfile(
                name="lewis",
                display_name="bad",
                description="bad",
                dollar_risk_per_trade=Decimal("100"),
                max_concurrent_positions=1,
                max_scale_ins=0,
                sl_multiple_of_n=Decimal("1"),
                tp_multiple_of_n=Decimal("2"),
                min_adx=Decimal("10"),
                min_confidence_pct=Decimal("101"),
                daily_loss_stop_dollars=Decimal("100"),
            )


class TestSelector:
    def test_phase_default_combine_returns_lewis(self):
        assert select_persona(phase="combine").name == "lewis"

    def test_phase_default_pa_returns_damian(self):
        assert select_persona(phase="pa").name == "damian"

    def test_phase_default_funded_returns_damian(self):
        assert select_persona(phase="funded").name == "damian"

    def test_override_beats_phase(self):
        assert select_persona(phase="combine", override="joe").name == "joe"

    def test_no_phase_returns_global_default(self):
        assert select_persona().name == "damian"

    def test_bad_override_raises(self):
        with pytest.raises(KeyError):
            select_persona(override="zorp")  # type: ignore[arg-type]

    def test_list_personas_has_three(self):
        assert len(list_personas()) == 3

    def test_get_by_name(self):
        sel = PersonaSelector(profiles={"lewis": LEWIS, "damian": DAMIAN, "joe": JOE})
        assert sel.get("lewis") is LEWIS

    def test_get_unknown_raises(self):
        sel = PersonaSelector(profiles={"lewis": LEWIS, "damian": DAMIAN, "joe": JOE})
        with pytest.raises(KeyError):
            sel.get("zorp")  # type: ignore[arg-type]

    def test_rejects_global_default_not_in_profiles(self):
        with pytest.raises(ValueError):
            PersonaSelector(profiles={"lewis": LEWIS}, global_default="damian")

    def test_list_names(self):
        sel = PersonaSelector(profiles={"lewis": LEWIS, "damian": DAMIAN, "joe": JOE})
        assert set(sel.list_names()) == {"lewis", "damian", "joe"}


class TestPerPersonaFactories:
    def test_lewis_factory_returns_copy(self):
        from risk.personas import lewis_profile

        a = lewis_profile()
        b = lewis_profile()
        assert a == b
        assert a is not b

    def test_damian_factory(self):
        from risk.personas import damian_profile

        assert damian_profile().name == "damian"

    def test_joe_factory(self):
        from risk.personas import joe_profile

        assert joe_profile().name == "joe"
