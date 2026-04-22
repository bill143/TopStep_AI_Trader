# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Settings router tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for /api/settings/* — get + update user settings."""

from __future__ import annotations

import base64
import os
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient


@contextmanager
def _env():
    prev = dict(os.environ)
    os.environ["JWT_SECRET"] = "x" * 64
    os.environ["MASTER_ENCRYPTION_KEY"] = base64.b64encode(b"\x01" * 32).decode()
    os.environ["ENVIRONMENT"] = "development"
    os.environ["TOPSTEP_AUTH_STORE"] = "memory"
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(prev)


@pytest.fixture
def client():
    with _env():
        from app.services.api_gateway.main import create_app
        from app.services.api_gateway.routers import auth_router as ar
        from app.services.api_gateway.routers.settings_router import reset_settings_store
        from app.settings.base import get_root_settings

        get_root_settings.cache_clear()
        ar.reset_for_tests()
        reset_settings_store()
        app = create_app()
        with TestClient(app) as tc:
            tc.post("/auth/register", json={
                "email": "settings@test.com", "password": "correct-horse-battery", "role": "trader",
            })
            r = tc.post("/auth/login", json={
                "email": "settings@test.com", "password": "correct-horse-battery",
            })
            tc.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
            yield tc
        get_root_settings.cache_clear()


class TestSettingsGet:
    def test_get_defaults(self, client):
        r = client.get("/api/settings/")
        assert r.status_code == 200
        data = r.json()
        assert data["settings"]["theme"] == "dark"
        assert data["settings"]["default_symbol"] == "ES"
        assert data["settings"]["default_contracts"] == 1

    def test_get_unauthenticated(self):
        with _env():
            from app.services.api_gateway.main import create_app
            from app.services.api_gateway.routers import auth_router as ar
            from app.settings.base import get_root_settings

            get_root_settings.cache_clear()
            ar.reset_for_tests()
            app = create_app()
            with TestClient(app) as tc:
                r = tc.get("/api/settings/")
                assert r.status_code == 401
            get_root_settings.cache_clear()


class TestSettingsUpdate:
    def test_update_theme(self, client):
        r = client.get("/api/settings/")
        settings = r.json()["settings"]
        settings["theme"] = "light"
        r = client.put("/api/settings/", json=settings)
        assert r.status_code == 200
        assert r.json()["settings"]["theme"] == "light"

    def test_update_default_symbol(self, client):
        r = client.get("/api/settings/")
        settings = r.json()["settings"]
        settings["default_symbol"] = "NQ"
        r = client.put("/api/settings/", json=settings)
        assert r.status_code == 200
        assert r.json()["settings"]["default_symbol"] == "NQ"

    def test_broker_credentials_masked_on_read(self, client):
        r = client.get("/api/settings/")
        settings = r.json()["settings"]
        settings["broker_credentials"]["tradovate_password"] = "my-secret-password"
        client.put("/api/settings/", json=settings)

        r = client.get("/api/settings/")
        creds = r.json()["settings"]["broker_credentials"]
        # Password should be masked, not returned in clear
        assert creds["tradovate_password"] is not None
        assert "my-secret" not in (creds["tradovate_password"] or "")

    def test_notifications_toggle(self, client):
        r = client.get("/api/settings/")
        settings = r.json()["settings"]
        settings["notifications"]["telegram_enabled"] = True
        settings["notifications"]["telegram_chat_id"] = "12345"
        r = client.put("/api/settings/", json=settings)
        assert r.status_code == 200
        assert r.json()["settings"]["notifications"]["telegram_enabled"] is True
        assert r.json()["settings"]["notifications"]["telegram_chat_id"] == "12345"

    def test_persists_across_reads(self, client):
        r = client.get("/api/settings/")
        settings = r.json()["settings"]
        settings["timezone"] = "UTC"
        client.put("/api/settings/", json=settings)

        r = client.get("/api/settings/")
        assert r.json()["settings"]["timezone"] == "UTC"
