"""TopStep compliance rule engine.

Every module in this package must encode a rule from the official TopStep
Combine / PA / Funded rulebook. Each rule is a self-contained module with
a ``check(...)`` method that returns a ``RuleDecision``; aggregators compose
multiple rules. This separation keeps each rule verifiable in isolation
(100 % branch coverage floor).
"""

from risk.topstep_rules.consistency_rule import (
    ConsistencyRule,
    ConsistencyVerdict,
    DailyPnlRecord,
)
from risk.topstep_rules.lifetime_mll import LifetimeMllGuard, LifetimeMllVerdict
from risk.topstep_rules.trailing_drawdown_ledger import (
    TddLock,
    TrailingDrawdownLedger,
    TrailingDrawdownSnapshot,
)

__all__ = [
    "ConsistencyRule",
    "ConsistencyVerdict",
    "DailyPnlRecord",
    "LifetimeMllGuard",
    "LifetimeMllVerdict",
    "TddLock",
    "TrailingDrawdownLedger",
    "TrailingDrawdownSnapshot",
]
