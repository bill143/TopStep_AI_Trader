"""Unit tests for LiveModeController — every refusal path + happy path."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from app.services.auth.stores import AuthUser, InMemoryUserStore
from app.services.execution.live_mode_controller import (
    LiveModeController,
    LiveModeState,
    LiveModeTransitionError,
)


@dataclass
class _FakeMfaService:
    accept_any: bool = True

    def verify(self, secret: str, code: str) -> bool:
        return self.accept_any and bool(code)


@dataclass
class _FakeAudit:
    logs: list[dict] = field(default_factory=list)

    async def log(self, **kwargs):
        self.logs.append(kwargs)
        return kwargs


async def _seed_admin(store: InMemoryUserStore, *, mfa_enabled: bool = True) -> AuthUser:
    user = await store.create(
        email="admin@example.com", password_hash="hashed", role="admin"
    )
    if mfa_enabled:
        await store.set_mfa_secret(user.id, "JBSWY3DPEHPK3PXP")
        await store.activate_mfa(user.id)
    return user


@pytest.mark.asyncio
class TestLiveModeController:
    async def test_default_mode_is_paper(self):
        c = LiveModeController(
            user_store=InMemoryUserStore(),
            mfa=_FakeMfaService(),
            audit_repo=_FakeAudit(),
        )
        account_id = uuid4()
        assert c.get_mode(account_id) is LiveModeState.PAPER
        assert c.is_live(account_id) is False

    async def test_enable_live_happy_path(self):
        store = InMemoryUserStore()
        admin = await _seed_admin(store)
        audit = _FakeAudit()
        c = LiveModeController(user_store=store, mfa=_FakeMfaService(), audit_repo=audit)
        account_id = uuid4()
        dec = await c.enable_live(
            account_id=account_id,
            actor_user_id=admin.id,
            mfa_code="123456",
            reason="manual go-live for NQ",
            kill_switch_tripped=False,
        )
        assert dec.state is LiveModeState.LIVE
        assert c.is_live(account_id) is True
        assert any(log["action"] == "live_mode_enabled" for log in audit.logs)

    async def test_kill_switch_blocks_enable(self):
        store = InMemoryUserStore()
        admin = await _seed_admin(store)
        c = LiveModeController(user_store=store, mfa=_FakeMfaService(), audit_repo=_FakeAudit())
        with pytest.raises(LiveModeTransitionError) as ei:
            await c.enable_live(
                account_id=uuid4(),
                actor_user_id=admin.id,
                mfa_code="123456",
                reason="go live",
                kill_switch_tripped=True,
            )
        assert ei.value.code == "kill_switch_tripped"

    async def test_missing_reason_refused(self):
        store = InMemoryUserStore()
        admin = await _seed_admin(store)
        c = LiveModeController(user_store=store, mfa=_FakeMfaService(), audit_repo=_FakeAudit())
        with pytest.raises(LiveModeTransitionError) as ei:
            await c.enable_live(
                account_id=uuid4(),
                actor_user_id=admin.id,
                mfa_code="123456",
                reason="  ",
                kill_switch_tripped=False,
            )
        assert ei.value.code == "reason_required"

    async def test_non_admin_refused(self):
        store = InMemoryUserStore()
        trader = await store.create(
            email="t@example.com", password_hash="h", role="trader"
        )
        await store.set_mfa_secret(trader.id, "JBSWY3DPEHPK3PXP")
        await store.activate_mfa(trader.id)
        c = LiveModeController(user_store=store, mfa=_FakeMfaService(), audit_repo=_FakeAudit())
        with pytest.raises(LiveModeTransitionError) as ei:
            await c.enable_live(
                account_id=uuid4(),
                actor_user_id=trader.id,
                mfa_code="123456",
                reason="go live",
                kill_switch_tripped=False,
            )
        assert ei.value.code == "role_denied"

    async def test_mfa_not_enrolled_refused(self):
        store = InMemoryUserStore()
        admin = await _seed_admin(store, mfa_enabled=False)
        c = LiveModeController(user_store=store, mfa=_FakeMfaService(), audit_repo=_FakeAudit())
        with pytest.raises(LiveModeTransitionError) as ei:
            await c.enable_live(
                account_id=uuid4(),
                actor_user_id=admin.id,
                mfa_code="123456",
                reason="go live",
                kill_switch_tripped=False,
            )
        assert ei.value.code == "mfa_not_enrolled"

    async def test_bad_mfa_refused(self):
        store = InMemoryUserStore()
        admin = await _seed_admin(store)
        c = LiveModeController(
            user_store=store, mfa=_FakeMfaService(accept_any=False), audit_repo=_FakeAudit()
        )
        with pytest.raises(LiveModeTransitionError) as ei:
            await c.enable_live(
                account_id=uuid4(),
                actor_user_id=admin.id,
                mfa_code="000000",
                reason="go live",
                kill_switch_tripped=False,
            )
        assert ei.value.code == "mfa_invalid"

    async def test_disable_live_writes_audit(self):
        audit = _FakeAudit()
        c = LiveModeController(
            user_store=InMemoryUserStore(), mfa=_FakeMfaService(), audit_repo=audit
        )
        account_id = uuid4()
        # Force live state for the test.
        c._modes[account_id] = LiveModeState.LIVE  # type: ignore[attr-defined]
        dec = await c.disable_live(account_id=account_id, actor_user_id=None, reason="back to paper")
        assert dec.state is LiveModeState.PAPER
        assert any(log["action"] == "live_mode_disabled" for log in audit.logs)

    async def test_on_kill_switch_trip_reverts_all_live(self):
        audit = _FakeAudit()
        c = LiveModeController(
            user_store=InMemoryUserStore(), mfa=_FakeMfaService(), audit_repo=audit
        )
        a1 = uuid4()
        a2 = uuid4()
        c._modes[a1] = LiveModeState.LIVE  # type: ignore[attr-defined]
        c._modes[a2] = LiveModeState.PAPER  # type: ignore[attr-defined]
        await c.on_kill_switch_trip()
        assert c.get_mode(a1) is LiveModeState.PAPER
        assert c.get_mode(a2) is LiveModeState.PAPER


# silence linter on unused imports retained for type-checking parity
_ = (UUID, datetime, timezone)
