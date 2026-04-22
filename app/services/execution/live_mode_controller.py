"""LiveModeController — MFA-gated live-trading toggle.

Design invariants
-----------------
1. **Live mode is off by default.** Every process boots into paper.
2. **Flipping to live requires:**
   * actor with ``admin`` role
   * a valid MFA TOTP code
   * a non-empty human-readable reason (written to ``audit_events``)
3. **The kill-switch wins.** If the switch is tripped, ``enable_live()`` is
   rejected and ``disable_live()`` is forced. The controller subscribes to
   kill-switch trips and auto-flips back to paper.
4. **Every transition writes an audit event.** Action names:
   ``live_mode_enabled``, ``live_mode_disabled``, ``live_mode_denied``.
5. **Controllers are per-account.** Different accounts can be in different
   modes at once; the class stores state keyed on ``account_id``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from uuid import UUID

from app.persistence.repositories.audit_event_repository import AuditEventRepository
from app.services.auth.mfa import MfaService
from app.services.auth.stores import UserStore


log = logging.getLogger(__name__)


class LiveModeState(str, Enum):
    PAPER = "paper"
    LIVE = "live"


class LiveModeTransitionError(RuntimeError):
    """Raised when a transition is refused (role, MFA, kill-switch)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class LiveModeDecision:
    account_id: UUID
    state: LiveModeState
    actor_user_id: UUID | None
    reason: str | None
    decided_at: datetime


class LiveModeController:
    """Per-process controller holding mode state for every account."""

    def __init__(
        self,
        *,
        user_store: UserStore,
        mfa: MfaService,
        audit_repo: AuditEventRepository,
    ) -> None:
        self._store = user_store
        self._mfa = mfa
        self._audit = audit_repo
        self._modes: dict[UUID, LiveModeState] = {}
        self._last_decisions: dict[UUID, LiveModeDecision] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_mode(self, account_id: UUID) -> LiveModeState:
        return self._modes.get(account_id, LiveModeState.PAPER)

    def is_live(self, account_id: UUID) -> bool:
        return self.get_mode(account_id) is LiveModeState.LIVE

    def last_decision(self, account_id: UUID) -> LiveModeDecision | None:
        return self._last_decisions.get(account_id)

    async def enable_live(
        self,
        *,
        account_id: UUID,
        actor_user_id: UUID,
        mfa_code: str,
        reason: str,
        kill_switch_tripped: bool,
    ) -> LiveModeDecision:
        """Flip an account into live mode. Raises ``LiveModeTransitionError`` on refusal."""
        now = datetime.now(timezone.utc)

        if kill_switch_tripped:
            await self._audit_denied(
                account_id=account_id,
                actor_user_id=actor_user_id,
                reason_code="kill_switch_tripped",
                reason_detail=reason,
                now=now,
            )
            raise LiveModeTransitionError(
                "kill_switch_tripped",
                "cannot enable live mode while kill switch is tripped",
            )

        if not reason or not reason.strip():
            await self._audit_denied(
                account_id=account_id,
                actor_user_id=actor_user_id,
                reason_code="reason_required",
                reason_detail=None,
                now=now,
            )
            raise LiveModeTransitionError(
                "reason_required",
                "a non-empty reason is required to enable live mode",
            )

        user = await self._store.get_by_id(actor_user_id)
        if user is None or user.role != "admin":
            await self._audit_denied(
                account_id=account_id,
                actor_user_id=actor_user_id,
                reason_code="role_denied",
                reason_detail=reason,
                now=now,
            )
            raise LiveModeTransitionError(
                "role_denied",
                "only admin users can enable live mode",
            )

        if not user.mfa_enabled or user.mfa_secret is None:
            await self._audit_denied(
                account_id=account_id,
                actor_user_id=actor_user_id,
                reason_code="mfa_not_enrolled",
                reason_detail=reason,
                now=now,
            )
            raise LiveModeTransitionError(
                "mfa_not_enrolled",
                "actor must have MFA enrolled to enable live mode",
            )

        if not self._mfa.verify(user.mfa_secret, mfa_code):
            await self._audit_denied(
                account_id=account_id,
                actor_user_id=actor_user_id,
                reason_code="mfa_invalid",
                reason_detail=reason,
                now=now,
            )
            raise LiveModeTransitionError(
                "mfa_invalid",
                "invalid MFA code",
            )

        # Approved.
        self._modes[account_id] = LiveModeState.LIVE
        decision = LiveModeDecision(
            account_id=account_id,
            state=LiveModeState.LIVE,
            actor_user_id=actor_user_id,
            reason=reason.strip(),
            decided_at=now,
        )
        self._last_decisions[account_id] = decision
        await self._audit.log(
            action="live_mode_enabled",
            actor_user_id=actor_user_id,
            object_kind="account",
            object_id=str(account_id),
            reason=reason.strip(),
            occurred_at=now,
        )
        log.warning(
            "LIVE MODE ENABLED account=%s actor=%s reason=%r",
            account_id, actor_user_id, reason,
        )
        return decision

    async def disable_live(
        self,
        *,
        account_id: UUID,
        actor_user_id: UUID | None,
        reason: str,
    ) -> LiveModeDecision:
        """Flip back to paper. Always allowed (and is called automatically on kill-switch trip)."""
        now = datetime.now(timezone.utc)
        self._modes[account_id] = LiveModeState.PAPER
        decision = LiveModeDecision(
            account_id=account_id,
            state=LiveModeState.PAPER,
            actor_user_id=actor_user_id,
            reason=reason,
            decided_at=now,
        )
        self._last_decisions[account_id] = decision
        await self._audit.log(
            action="live_mode_disabled",
            actor_user_id=actor_user_id,
            object_kind="account",
            object_id=str(account_id),
            reason=reason,
            occurred_at=now,
        )
        log.warning("LIVE MODE DISABLED account=%s reason=%r", account_id, reason)
        return decision

    async def on_kill_switch_trip(self, reason: Literal["tripped"] = "tripped") -> None:
        """Force every account to paper when the kill switch trips."""
        for account_id in list(self._modes.keys()):
            if self._modes[account_id] is LiveModeState.LIVE:
                await self.disable_live(
                    account_id=account_id,
                    actor_user_id=None,
                    reason=f"kill_switch:{reason}",
                )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _audit_denied(
        self,
        *,
        account_id: UUID,
        actor_user_id: UUID,
        reason_code: str,
        reason_detail: str | None,
        now: datetime,
    ) -> None:
        await self._audit.log(
            action="live_mode_denied",
            actor_user_id=actor_user_id,
            object_kind="account",
            object_id=str(account_id),
            reason=f"{reason_code}: {reason_detail or ''}".rstrip(": "),
            occurred_at=now,
        )
