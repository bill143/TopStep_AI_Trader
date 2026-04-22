# 05 — Emergency kill-switch

When something is wrong, stop trading FIRST and investigate SECOND.

## Immediate (manual trip)

**From Python** (Step 2 shipped):

```python
import asyncio
from risk.kill_switch.unified_kill_switch import TripReason, UnifiedKillSwitch

# `kill` is your running UnifiedKillSwitch instance (hand-wired or injected
# by the live orchestrator in Step 3).

async def emergency():
    await kill.trip(
        TripReason.MANUAL,
        message="operator escalation",
        context={"reason": "what you saw"},
    )

asyncio.run(emergency())
```

Effects:

1. All working orders are cancelled.
2. All open positions are flattened (unless `flatten_on_trip=False`).
3. The switch latches to `TRIPPED` — every new order is blocked.
4. The kill event is written to the audit log (`compliance/`).

## From the RPC controller (Step 3)

Once the RPC controller ships, `/killswitch trip`  in Telegram / Discord will
do the same. Authorisation is enforced by the controller.

## What auto-trips the switch

| Trigger | Source |
|---|---|
| TDD breach | `TrailingDrawdownLedger.snapshot().breached` → orchestrator trips |
| MLL breach | `LifetimeMllGuard.evaluate(...).breached` → orchestrator trips |
| Daily-loss breach | `UnifiedKillSwitch.check_daily_loss(pnl)` |
| Consecutive losses | `UnifiedKillSwitch.check_consecutive_losses()` (default = 3) |
| Broker disconnect | `TripReason.BROKER_DISCONNECT` — live adapter signals in Step 3 |
| Stale data | `TripReason.STALE_DATA` — `StaleBarGuard` emits alert, orchestrator trips |

## Re-arming

```python
kill.reset(authoriser="bill", mfa_token="<TOTP code>")
```

MFA is enforced — `reset()` raises `PermissionError` on a bad token.
**Never wire the verifier to accept any token in production.** The Step-1
fake verifier is for tests only.

Reset also clears the consecutive-losses counter. The operator must
investigate the root cause before re-arming.

## Log of every trip

Every trip writes to the audit log (`compliance/topstep_audit_log.py`) as
`AuditEventKind.KILL_SWITCH_TRIPPED`. Run

```python
from compliance.topstep_audit_log import AuditEventKind, TopStepAuditLog
audit = TopStepAuditLog(path="path/to/audit.jsonl")
print(audit.count(AuditEventKind.KILL_SWITCH_TRIPPED))
print(audit.tail(n=10))
```

to see the last 10 trips and who triggered them.
