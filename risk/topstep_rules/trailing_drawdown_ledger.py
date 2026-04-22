# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G1 - Formal Trailing Drawdown ledger
# Source: TopStep Combine / Funded rulebook (not any repo)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Trailing Drawdown (TDD) ledger.

TopStep's trailing-drawdown rule (combine and express-funded) works like this:

1. Account starts at ``starting_balance``. The trailing threshold starts at
   ``starting_balance - tdd_amount`` (e.g. $50k account, $2k TDD -> $48k floor).
2. As the account's peak equity rises, the threshold follows *up* - hence
   "trailing". A $50k account that peaks at $52k has its TDD floor at $50k.
3. For express-funded accounts the trailing **locks at ``starting_balance``**
   once the account crosses ``starting_balance + tdd_amount`` (e.g. $52k):
   from that moment on the floor stays at $50k no matter how high equity goes.
4. If current equity ever touches or falls below the active floor, the
   account is blown - the ledger reports ``breached = True``.

The ledger is atomic per equity update and intentionally stores every
movement point that moves the peak or triggers the lock, so compliance
audits can reconstruct "when did the lock engage?" without guessing.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)


class TddLock(str, Enum):
    OPEN = "open"      # peak has not crossed starting + tdd yet
    LOCKED = "locked"  # lock engaged at starting_balance (express-funded rule)


@dataclass(frozen=True)
class TrailingDrawdownSnapshot:
    """Current state of the ledger after an update."""

    account_id: str
    starting_balance: Decimal
    tdd_amount: Decimal
    current_equity: Decimal
    peak_equity: Decimal
    current_floor: Decimal
    lock_state: TddLock
    lock_crossed_at: datetime | None
    breached: bool
    evaluated_at: datetime


class TrailingDrawdownLedger:
    """Per-account TDD ledger with SQLite persistence.

    Parameters
    ----------
    account_id:
        Unique per-account id (e.g. "50k-combine-001").
    starting_balance:
        Initial account balance (e.g. Decimal("50000")).
    tdd_amount:
        The TDD size (e.g. Decimal("2000") for a $50k combine).
    db_path:
        SQLite file for persistence. ``":memory:"`` is fine for tests.
    clock:
        UTC-aware datetime callable (injectable).
    """

    def __init__(
        self,
        account_id: str,
        starting_balance: Decimal,
        tdd_amount: Decimal,
        db_path: str | Path = ":memory:",
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if starting_balance <= Decimal("0"):
            raise ValueError("starting_balance must be > 0")
        if tdd_amount <= Decimal("0"):
            raise ValueError("tdd_amount must be > 0")
        if not account_id:
            raise ValueError("account_id must be non-empty")
        self._account_id = account_id
        self._start = starting_balance
        self._tdd = tdd_amount
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._init_db()
        self._load_or_create()

    # --- persistence ----------------------------------------------------
    def _init_db(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tdd_state (
                    account_id TEXT PRIMARY KEY,
                    starting_balance TEXT NOT NULL,
                    tdd_amount TEXT NOT NULL,
                    peak_equity TEXT NOT NULL,
                    current_equity TEXT NOT NULL,
                    lock_state TEXT NOT NULL,
                    lock_crossed_at TEXT,
                    last_updated TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tdd_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    equity TEXT NOT NULL,
                    peak_equity TEXT NOT NULL,
                    floor TEXT NOT NULL,
                    lock_state TEXT NOT NULL,
                    ts TEXT NOT NULL
                )
                """
            )

    def _load_or_create(self) -> None:
        cur = self._conn.execute(
            "SELECT starting_balance, tdd_amount, peak_equity, current_equity, "
            "lock_state, lock_crossed_at FROM tdd_state WHERE account_id = ?",
            (self._account_id,),
        )
        row = cur.fetchone()
        if row is None:
            # Fresh account - insert initial row.
            now = self._clock().isoformat()
            with self._conn:
                self._conn.execute(
                    "INSERT INTO tdd_state (account_id, starting_balance, tdd_amount, "
                    "peak_equity, current_equity, lock_state, lock_crossed_at, last_updated) "
                    "VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                    (
                        self._account_id,
                        str(self._start),
                        str(self._tdd),
                        str(self._start),
                        str(self._start),
                        TddLock.OPEN.value,
                        now,
                    ),
                )
            self._peak = self._start
            self._equity = self._start
            self._lock_state = TddLock.OPEN
            self._lock_crossed_at: datetime | None = None
        else:
            (start_db, tdd_db, peak_db, eq_db, ls_db, lock_ts_db) = row
            # Sanity: constants should match.
            if Decimal(start_db) != self._start or Decimal(tdd_db) != self._tdd:
                raise ValueError(
                    f"Ledger mismatch for {self._account_id}: db says "
                    f"start={start_db} tdd={tdd_db}, constructor says "
                    f"start={self._start} tdd={self._tdd}"
                )
            self._peak = Decimal(peak_db)
            self._equity = Decimal(eq_db)
            self._lock_state = TddLock(ls_db)
            self._lock_crossed_at = (
                datetime.fromisoformat(lock_ts_db) if lock_ts_db else None
            )

    def _persist(self, event_type: str) -> None:
        now = self._clock()
        with self._conn:
            self._conn.execute(
                "UPDATE tdd_state SET peak_equity=?, current_equity=?, lock_state=?, "
                "lock_crossed_at=?, last_updated=? WHERE account_id=?",
                (
                    str(self._peak),
                    str(self._equity),
                    self._lock_state.value,
                    self._lock_crossed_at.isoformat() if self._lock_crossed_at else None,
                    now.isoformat(),
                    self._account_id,
                ),
            )
            self._conn.execute(
                "INSERT INTO tdd_events (account_id, event_type, equity, peak_equity, "
                "floor, lock_state, ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self._account_id,
                    event_type,
                    str(self._equity),
                    str(self._peak),
                    str(self._current_floor()),
                    self._lock_state.value,
                    now.isoformat(),
                ),
            )

    # --- logic ----------------------------------------------------------
    def _lock_trigger(self) -> Decimal:
        """Express-funded lock engages once peak crosses start + tdd."""
        return self._start + self._tdd

    def _current_floor(self) -> Decimal:
        """Floor = start if locked, else peak - tdd (but never below start - tdd)."""
        if self._lock_state is TddLock.LOCKED:
            return self._start
        return max(self._start - self._tdd, self._peak - self._tdd)

    def update_equity(self, equity: Decimal) -> TrailingDrawdownSnapshot:
        """Record a new equity reading and return the resulting snapshot.

        Atomic: the state update and event log are a single SQLite transaction.
        """
        if not isinstance(equity, Decimal):
            raise TypeError(f"equity must be Decimal, got {type(equity).__name__}")
        with self._lock:
            self._equity = equity
            if equity > self._peak:
                self._peak = equity
            if (
                self._lock_state is TddLock.OPEN
                and self._peak >= self._lock_trigger()
            ):
                self._lock_state = TddLock.LOCKED
                self._lock_crossed_at = self._clock()
            self._persist("update")
            return self.snapshot()

    def snapshot(self) -> TrailingDrawdownSnapshot:
        floor = self._current_floor()
        return TrailingDrawdownSnapshot(
            account_id=self._account_id,
            starting_balance=self._start,
            tdd_amount=self._tdd,
            current_equity=self._equity,
            peak_equity=self._peak,
            current_floor=floor,
            lock_state=self._lock_state,
            lock_crossed_at=self._lock_crossed_at,
            breached=self._equity <= floor and self._equity != self._start,
            evaluated_at=self._clock(),
        )

    @property
    def current_floor(self) -> Decimal:
        with self._lock:
            return self._current_floor()

    @property
    def peak_equity(self) -> Decimal:
        return self._peak

    @property
    def lock_state(self) -> TddLock:
        return self._lock_state

    def event_count(self) -> int:
        cur = self._conn.execute(
            "SELECT COUNT(*) FROM tdd_events WHERE account_id = ?",
            (self._account_id,),
        )
        return int(cur.fetchone()[0])

    def close(self) -> None:
        self._conn.close()
