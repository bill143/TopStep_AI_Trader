# CLEAN-ROOM IMPLEMENTATION
# Covers the fail-closed auth-store wiring contract landed alongside
# _extraction_reports/40_auth_store_wiring.md (recommendation #1).

"""Lifespan wiring: TOPSTEP_AUTH_STORE is required and explicit.

The gateway used to silently fall back to ``InMemoryUserStore`` when the env
var was unset in non-production environments, which caused a production-
shaped failure (every login 401 because the seeded admin lived in Postgres
but the store was empty). These tests pin the new contract:

* ``TOPSTEP_AUTH_STORE=db``     → ``app.state.user_store`` is ``DbUserStore``
* ``TOPSTEP_AUTH_STORE=memory`` → ``app.state.user_store`` is ``InMemoryUserStore``
* unset or any other value     → ``RuntimeError`` raised during app startup
"""

from __future__ import annotations

import base64
import os
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient


@contextmanager
def _base_env():
    """Minimum env for settings to load. Does NOT set TOPSTEP_AUTH_STORE."""
    prev = dict(os.environ)
    os.environ["JWT_SECRET"] = "x" * 64
    os.environ["MASTER_ENCRYPTION_KEY"] = base64.b64encode(b"\x01" * 32).decode()
    os.environ["ENVIRONMENT"] = "development"
    os.environ.pop("TOPSTEP_AUTH_STORE", None)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(prev)


def _build_app():
    """Build a fresh app with current env. Call inside _base_env()."""
    from app.services.api_gateway.main import create_app
    from app.settings.base import get_root_settings

    get_root_settings.cache_clear()
    return create_app()


def test_db_mode_binds_db_user_store(monkeypatch):
    from app.services.auth.stores import DbUserStore

    with _base_env():
        os.environ["TOPSTEP_AUTH_STORE"] = "db"
        # We're testing the selector, not the async engine. Stub the DB bind
        # so the test is hermetic and doesn't require Postgres.
        import app.persistence.session as session_mod

        monkeypatch.setattr(session_mod, "_ensure_bound", lambda: None)

        app = _build_app()
        with TestClient(app):
            assert isinstance(app.state.user_store, DbUserStore)


def test_memory_mode_binds_in_memory_user_store():
    from app.services.auth.stores import InMemoryUserStore

    with _base_env():
        os.environ["TOPSTEP_AUTH_STORE"] = "memory"
        app = _build_app()
        with TestClient(app):
            assert isinstance(app.state.user_store, InMemoryUserStore)


def test_unset_raises_runtime_error():
    with _base_env():
        # TOPSTEP_AUTH_STORE already popped by _base_env.
        app = _build_app()
        with pytest.raises(RuntimeError, match="TOPSTEP_AUTH_STORE"):
            with TestClient(app):
                pass


def test_invalid_value_raises_runtime_error():
    with _base_env():
        os.environ["TOPSTEP_AUTH_STORE"] = "sqlite"  # not a valid mode
        app = _build_app()
        with pytest.raises(RuntimeError, match="TOPSTEP_AUTH_STORE"):
            with TestClient(app):
                pass
