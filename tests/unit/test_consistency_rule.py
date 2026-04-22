# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G3 - Consistency rule
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for ConsistencyRule. 100% branch coverage target."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from risk.topstep_rules.consistency_rule import (
    ConsistencyAction,
    ConsistencyRule,
)


class TestConstruction:
    def test_rejects_zero_limit(self):
        with pytest.raises(ValueError):
            ConsistencyRule(limit_share=Decimal("0"))

    def test_rejects_limit_over_one(self):
        with pytest.raises(ValueError):
            ConsistencyRule(limit_share=Decimal("1"))

    def test_rejects_warn_margin_exceeds_limit(self):
        with pytest.raises(ValueError):
            ConsistencyRule(limit_share=Decimal("0.5"), warn_margin=Decimal("0.5"))

    def test_rejects_negative_warn_margin(self):
        with pytest.raises(ValueError):
            ConsistencyRule(limit_share=Decimal("0.5"), warn_margin=Decimal("-0.1"))

    def test_rejects_bad_mode(self):
        with pytest.raises(ValueError):
            ConsistencyRule(mode="nuclear")  # type: ignore[arg-type]


class TestNoDays:
    def test_current_verdict_with_no_records(self):
        rule = ConsistencyRule()
        v = rule.current_verdict
        assert v.action is ConsistencyAction.PASS
        assert rule.days_recorded == 0


class TestRecording:
    def test_record_requires_decimal(self):
        rule = ConsistencyRule()
        with pytest.raises(TypeError):
            rule.record_day(date(2026, 4, 21), 100)  # type: ignore[arg-type]

    def test_record_and_dedup(self):
        rule = ConsistencyRule()
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        rule.record_day(date(2026, 4, 21), Decimal("200"))  # overwrite
        assert rule.days_recorded == 1
        assert rule.current_verdict.max_day_pnl == Decimal("200")

    def test_multiple_days(self):
        rule = ConsistencyRule()
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        rule.record_day(date(2026, 4, 22), Decimal("150"))
        assert rule.days_recorded == 2


class TestVerdicts:
    def _rule(self, mode="hard"):
        return ConsistencyRule(
            limit_share=Decimal("0.5"),
            warn_margin=Decimal("0.1"),
            mode=mode,  # type: ignore[arg-type]
        )

    def test_pass_when_well_below_limit(self):
        rule = self._rule()
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        rule.record_day(date(2026, 4, 22), Decimal("150"))
        rule.record_day(date(2026, 4, 23), Decimal("150"))
        v = rule.current_verdict
        # 150 / 400 = 37.5 % < 40 % warn band -> PASS
        assert v.action is ConsistencyAction.PASS

    def test_warn_band_soft_block(self):
        rule = self._rule()
        rule.record_day(date(2026, 4, 21), Decimal("450"))
        rule.record_day(date(2026, 4, 22), Decimal("550"))
        # 550 / 1000 = 55 % > 50 % -> HARD_BLOCK (mode=hard)
        # Restructure: put max within warn band (>= 40 %, <= 50 %)
        rule2 = self._rule()
        rule2.record_day(date(2026, 4, 21), Decimal("600"))
        rule2.record_day(date(2026, 4, 22), Decimal("450"))
        # 600 / 1050 = 57.14 % -> HARD_BLOCK. Try 45 % share.
        rule3 = self._rule()
        rule3.record_day(date(2026, 4, 21), Decimal("45"))
        rule3.record_day(date(2026, 4, 22), Decimal("55"))
        # 55 / 100 = 55 % hard block
        rule4 = self._rule()
        rule4.record_day(date(2026, 4, 21), Decimal("45"))
        rule4.record_day(date(2026, 4, 22), Decimal("60"))
        # 60 / 105 = 57 % hard
        rule5 = self._rule()
        rule5.record_day(date(2026, 4, 21), Decimal("55"))
        rule5.record_day(date(2026, 4, 22), Decimal("65"))
        # 65 / 120 = 54 % hard
        rule6 = self._rule()
        rule6.record_day(date(2026, 4, 21), Decimal("60"))
        rule6.record_day(date(2026, 4, 22), Decimal("45"))
        # max 60 / cumulative 105 = 57 % hard
        # Want ~45 % share: max 45, cum 100 -> max = 45, other days sum 55
        rule7 = self._rule()
        rule7.record_day(date(2026, 4, 21), Decimal("45"))
        rule7.record_day(date(2026, 4, 22), Decimal("30"))
        rule7.record_day(date(2026, 4, 23), Decimal("25"))
        # max 45 / cum 100 = 45 % -> warn band (40-50) -> SOFT_BLOCK
        v = rule7.current_verdict
        assert v.action is ConsistencyAction.SOFT_BLOCK

    def test_hard_block_over_limit(self):
        rule = self._rule()
        rule.record_day(date(2026, 4, 21), Decimal("600"))
        rule.record_day(date(2026, 4, 22), Decimal("400"))
        v = rule.current_verdict
        # 600 / 1000 = 60 % > 50 % -> HARD_BLOCK
        assert v.action is ConsistencyAction.HARD_BLOCK

    def test_soft_mode_does_not_hard_block(self):
        rule = self._rule(mode="soft")
        rule.record_day(date(2026, 4, 21), Decimal("900"))
        rule.record_day(date(2026, 4, 22), Decimal("100"))
        v = rule.current_verdict
        assert v.action is ConsistencyAction.SOFT_BLOCK  # never hard in soft mode

    def test_loss_days_excluded_from_cumulative(self):
        rule = self._rule()
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        rule.record_day(date(2026, 4, 22), Decimal("-50"))
        rule.record_day(date(2026, 4, 23), Decimal("100"))
        v = rule.current_verdict
        # cumulative = 200 (losses excluded); max = 100; share = 50 % -> hard
        assert v.action is ConsistencyAction.HARD_BLOCK

    def test_only_loss_days_no_profitable(self):
        rule = self._rule()
        rule.record_day(date(2026, 4, 21), Decimal("-50"))
        v = rule.current_verdict
        assert v.action is ConsistencyAction.PASS
        assert v.max_day_share == Decimal("0")


class TestSimulate:
    def test_simulate_requires_decimal(self):
        rule = ConsistencyRule()
        with pytest.raises(TypeError):
            rule.simulate(date(2026, 4, 21), 100)  # type: ignore[arg-type]

    def test_simulate_replaces_existing(self):
        rule = ConsistencyRule(limit_share=Decimal("0.5"), warn_margin=Decimal("0.1"))
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        rule.record_day(date(2026, 4, 22), Decimal("100"))
        # Propose a 300 gain on 22nd instead of 100
        v = rule.simulate(date(2026, 4, 22), Decimal("300"))
        # cumulative = 100 + 300 = 400; max = 300; share = 75 % -> hard
        assert v.action is ConsistencyAction.HARD_BLOCK

    def test_simulate_first_day_ok(self):
        rule = ConsistencyRule()
        v = rule.simulate(date(2026, 4, 21), Decimal("500"))
        # Only one profitable day; share = 100 % -> hard block
        assert v.action is ConsistencyAction.HARD_BLOCK

    def test_simulate_non_profitable_proposal(self):
        rule = ConsistencyRule()
        rule.record_day(date(2026, 4, 21), Decimal("100"))
        v = rule.simulate(date(2026, 4, 22), Decimal("-200"))
        # Proposed loss; cumulative still 100 from day 1; share 100 % -> hard
        assert v.action is ConsistencyAction.HARD_BLOCK
