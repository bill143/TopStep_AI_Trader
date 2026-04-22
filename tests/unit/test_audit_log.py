# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §H - audit log
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for TopStepAuditLog."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from compliance.topstep_audit_log import AuditEventKind, TopStepAuditLog


class TestAuditLog:
    def test_record_and_count(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "audit.jsonl")
        assert log.count() == 0
        log.record(AuditEventKind.ENGINE_START, {"x": 1})
        assert log.count() == 1
        assert log.count(AuditEventKind.ENGINE_START) == 1
        assert log.count(AuditEventKind.ORDER_FILLED) == 0

    def test_decimal_serialised(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "audit.jsonl")
        log.record(AuditEventKind.EQUITY_SNAPSHOT, {"equity": Decimal("1234.56")})
        tail = log.tail()
        assert len(tail) == 1
        assert tail[0]["payload"]["equity"] == "1234.56"

    def test_datetime_serialised(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "audit.jsonl")
        log.record(AuditEventKind.SYSTEM_NOTE, {
            "at": datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        })
        tail = log.tail()
        assert tail[0]["payload"]["at"].startswith("2026-04-21")

    def test_tail_default(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "audit.jsonl")
        for i in range(100):
            log.record(AuditEventKind.SYSTEM_NOTE, {"i": i})
        t = log.tail(n=5)
        assert len(t) == 5
        assert t[-1]["payload"]["i"] == 99

    def test_tail_zero_returns_empty(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "audit.jsonl")
        log.record(AuditEventKind.SYSTEM_NOTE, {})
        assert log.tail(n=0) == []

    def test_tail_on_missing_file(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "nope.jsonl")
        # Before any record(); parent dir is created at __init__ but file isn't.
        assert log.tail() == []

    def test_count_on_missing_file(self, tmp_path: Path):
        log = TopStepAuditLog(path=tmp_path / "nope.jsonl")
        assert log.count() == 0

    def test_parent_dir_auto_created(self, tmp_path: Path):
        path = tmp_path / "sub" / "deep" / "audit.jsonl"
        log = TopStepAuditLog(path=path)
        log.record(AuditEventKind.ENGINE_START, {})
        assert path.is_file()
