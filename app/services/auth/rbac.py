# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - role-based access control
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Role-based access control.

Central authority for "which roles can do what". Service routes consult
this module rather than hard-coding role checks in-line.
"""

from __future__ import annotations

from typing import Literal

from app.contracts.auth import UserRole

# Action catalogue - every protected endpoint names one of these.
Action = Literal[
    "user.read", "user.write", "user.admin",
    "account.read", "account.write",
    "broker_key.read", "broker_key.write",
    "strategy.read", "strategy.write", "strategy.execute",
    "order.read", "order.write",
    "order.manual_override",
    "risk.read", "risk.reset_kill_switch",
    "agent.read", "agent.write",
    "backtest.run",
    "audit.read",
    "system.health",
]


# role -> set of allowed actions. "admin" has everything.
_ROLE_ACTIONS: dict[UserRole, frozenset[Action]] = {
    "viewer": frozenset({
        "user.read",
        "account.read",
        "strategy.read",
        "order.read",
        "risk.read",
        "agent.read",
        "system.health",
    }),
    "trader": frozenset({
        "user.read", "user.write",
        "account.read", "account.write",
        "broker_key.read", "broker_key.write",
        "strategy.read", "strategy.write", "strategy.execute",
        "order.read", "order.write", "order.manual_override",
        "risk.read",
        "agent.read", "agent.write",
        "backtest.run",
        "system.health",
    }),
    "admin": frozenset({
        "user.read", "user.write", "user.admin",
        "account.read", "account.write",
        "broker_key.read", "broker_key.write",
        "strategy.read", "strategy.write", "strategy.execute",
        "order.read", "order.write", "order.manual_override",
        "risk.read", "risk.reset_kill_switch",
        "agent.read", "agent.write",
        "backtest.run",
        "audit.read",
        "system.health",
    }),
}


def allows(role: UserRole, action: Action) -> bool:
    """True iff ``role`` may perform ``action``."""
    return action in _ROLE_ACTIONS.get(role, frozenset())


def require(role: UserRole, action: Action) -> None:
    """Raise ``PermissionError`` if ``role`` cannot perform ``action``."""
    if not allows(role, action):
        raise PermissionError(f"role {role!r} is not permitted to {action!r}")
