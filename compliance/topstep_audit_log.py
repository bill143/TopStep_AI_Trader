# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §H - append-only audit JSONL
# Source repos NOT copied.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Append-only TopStep audit log.

Writes every risk veto, every order submission, every fill, every kill-switch
trip to a JSONL file. JSONL chosen on purpose: crash-safe (one write per line)
and grep-friendly in a live incident.

Every record has:
  * ``ts``     - ISO-8601 UTC timestamp
  * ``kind``   - enum string
  * ``payload`` - arbitrary JSON-serialisable dict
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)


class AuditEventKind(str, Enum):
    RISK_VETO = "risk_veto"
    PRE_TRADE_APPROVAL = "pre_trade_approval"
    ORDER_SUBMITTED = "order_submitted"
    ORDER_FILLED = "order_filled"
    ORDER_CANCELLED = "order_cancelled"
    POSITION_OPENED = "position_opened"
    POSITION_CLOSED = "position_closed"
    EQUITY_SNAPSHOT = "equity_snapshot"
    TDD_UPDATE = "tdd_update"
    MLL_UPDATE = "mll_update"
    CONSISTENCY_UPDATE = "consistency_update"
    KILL_SWITCH_TRIPPED = "kill_switch_tripped"
    KILL_SWITCH_RESET = "kill_switch_reset"
    ENGINE_START = "engine_start"
    ENGINE_STOP = "engine_stop"
    SYSTEM_NOTE = "system_note"


def _default_encoder(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Not JSON serialisable: {type(obj).__name__}")


@dataclass
class TopStepAuditLog:
    """Thread-safe append-only JSONL writer.

    Parameters
    ----------
    path:
        File path (existing or new). Parent directory is created if missing.
    clock:
        UTC datetime provider - injectable for tests.
    """

    path: Path
    clock: Callable[[], datetime] = field(default_factory=lambda: (lambda: datetime.now(timezone.utc)))

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, kind: AuditEventKind, payload: dict[str, Any]) -> None:
        """Append one event."""
        record = {
            "ts": self.clock().isoformat(),
            "kind": kind.value,
            "payload": payload,
        }
        line = json.dumps(record, default=_default_encoder)
        with self._lock:
            # One open-append-close per write keeps us crash-safe without heavy locking.
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def count(self, kind: AuditEventKind | None = None) -> int:
        """Count records (optionally filtered by kind). Cheap for small logs."""
        if not self.path.is_file():
            return 0
        n = 0
        with self._lock, self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                if kind is None:
                    n += 1
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("kind") == kind.value:
                    n += 1
        return n

    def tail(self, n: int = 50) -> list[dict[str, Any]]:
        """Return the last ``n`` records as parsed dicts (most recent last)."""
        if n <= 0:
            return []
        if not self.path.is_file():
            return []
        with self._lock, self.path.open("r", encoding="utf-8") as fh:
            lines = fh.readlines()
        out: list[dict[str, Any]] = []
        for line in lines[-n:]:
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out
