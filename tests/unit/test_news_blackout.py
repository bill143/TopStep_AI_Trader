# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G5 - News blackout
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for NewsBlackoutService."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from risk.compliance.news_blackout import (
    NewsBlackoutService,
    NewsEvent,
    load_news_events,
)


def _ev(name="FOMC", kind="FOMC", severity="high",
        when=datetime(2026, 5, 1, 18, 0, tzinfo=timezone.utc),
        pre=15, post=30, symbols=()) -> NewsEvent:
    return NewsEvent(
        kind=kind,
        severity=severity,
        name=name,
        when_utc=when,
        pre_minutes=pre,
        post_minutes=post,
        symbols=symbols,
    )


class TestNewsEventModel:
    def test_naive_when_rejected(self):
        with pytest.raises(ValidationError):
            NewsEvent(
                kind="FOMC", severity="high", name="FOMC",
                when_utc=datetime(2026, 5, 1, 18, 0),  # naive
                pre_minutes=15, post_minutes=30,
            )

    def test_invalid_kind(self):
        with pytest.raises(ValidationError):
            NewsEvent(
                kind="ALIEN", severity="high", name="x",  # type: ignore[arg-type]
                when_utc=datetime(2026, 5, 1, 18, 0, tzinfo=timezone.utc),
                pre_minutes=0, post_minutes=0,
            )

    def test_pre_over_cap(self):
        with pytest.raises(ValidationError):
            NewsEvent(
                kind="FOMC", severity="high", name="x",
                when_utc=datetime(2026, 5, 1, 18, 0, tzinfo=timezone.utc),
                pre_minutes=999, post_minutes=0,
            )


class TestService:
    def test_check_before_window_is_clear(self):
        svc = NewsBlackoutService([_ev()])
        now = datetime(2026, 5, 1, 17, 0, tzinfo=timezone.utc)  # 1 hr before
        assert svc.check("MES", now) is None
        assert svc.is_blocked("MES", now) is False

    def test_inside_pre_window_blocks(self):
        svc = NewsBlackoutService([_ev()])
        now = datetime(2026, 5, 1, 17, 50, tzinfo=timezone.utc)  # 10 min before
        hit = svc.check("MES", now)
        assert hit is not None
        assert hit.event.kind == "FOMC"

    def test_inside_post_window_blocks(self):
        svc = NewsBlackoutService([_ev()])
        now = datetime(2026, 5, 1, 18, 20, tzinfo=timezone.utc)  # 20 min after
        assert svc.is_blocked("MES", now)

    def test_after_window_clear(self):
        svc = NewsBlackoutService([_ev()])
        now = datetime(2026, 5, 1, 19, 0, tzinfo=timezone.utc)  # 1 hr after
        assert svc.check("MES", now) is None

    def test_symbol_scope(self):
        svc = NewsBlackoutService([_ev(symbols=("MNQ",))])
        now = datetime(2026, 5, 1, 17, 50, tzinfo=timezone.utc)
        assert svc.is_blocked("MNQ", now)
        assert not svc.is_blocked("MES", now)

    def test_naive_now_rejected(self):
        svc = NewsBlackoutService([_ev()])
        with pytest.raises(ValueError):
            svc.check("MES", datetime(2026, 5, 1, 18, 0))

    def test_add_event_preserves_sort(self):
        svc = NewsBlackoutService()
        svc.add_event(_ev(when=datetime(2026, 5, 1, 18, 0, tzinfo=timezone.utc)))
        svc.add_event(_ev(name="CPI", kind="CPI",
                          when=datetime(2026, 4, 21, 12, 30, tzinfo=timezone.utc)))
        assert svc.events[0].name == "CPI"  # earlier event first

    def test_replace_events(self):
        svc = NewsBlackoutService([_ev()])
        svc.replace_events([_ev(name="CPI", kind="CPI")])
        assert len(svc.events) == 1
        assert svc.events[0].name == "CPI"

    def test_multiple_events_earliest_wins(self):
        svc = NewsBlackoutService([
            _ev(name="CPI", kind="CPI",
                when=datetime(2026, 4, 21, 12, 30, tzinfo=timezone.utc),
                pre=5, post=20),
            _ev(when=datetime(2026, 5, 1, 18, 0, tzinfo=timezone.utc)),
        ])
        now = datetime(2026, 4, 21, 12, 31, tzinfo=timezone.utc)
        hit = svc.check("MES", now)
        assert hit.event.kind == "CPI"

    def test_naive_when_converted_to_utc(self):
        # tz-aware non-UTC -> coerced to UTC
        from datetime import timezone as tz

        offset = tz(timedelta(hours=-5))
        ev = _ev(when=datetime(2026, 5, 1, 13, 0, tzinfo=offset))  # 18:00 UTC
        assert ev.when_utc.utcoffset() == timedelta(0)


class TestYamlLoader:
    def test_real_news_yaml(self, project_root: Path):
        events = load_news_events(project_root / "config" / "schedules" / "news_events.yaml")
        assert len(events) >= 3
        kinds = {e.kind for e in events}
        assert "FOMC" in kinds and "CPI" in kinds and "NFP" in kinds

    def test_missing_file(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_news_events(tmp_path / "nope.yaml")

    def test_empty_yaml(self, tmp_path: Path):
        p = tmp_path / "empty.yaml"
        p.write_text("")
        assert load_news_events(p) == ()
