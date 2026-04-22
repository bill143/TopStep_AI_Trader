# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Strategy CRUD router tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for /api/strategies/* CRUD."""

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
        from app.services.api_gateway.routers.strategies_router import reset_strategies_store
        from app.settings.base import get_root_settings

        get_root_settings.cache_clear()
        ar.reset_for_tests()
        reset_strategies_store()
        app = create_app()
        with TestClient(app) as tc:
            # Register and login
            tc.post("/auth/register", json={
                "email": "s@test.com", "password": "correct-horse-battery", "role": "trader",
            })
            r = tc.post("/auth/login", json={
                "email": "s@test.com", "password": "correct-horse-battery",
            })
            tc.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
            yield tc
        get_root_settings.cache_clear()


STRATEGY_BODY = {
    "name": "MES Scalper",
    "symbol": "MES",
    "timeframe_minutes": 5,
    "direction_bias": "both",
    "max_contracts": 2,
    "stop_ticks": 8,
    "take_profit_ticks": 16,
}


class TestStrategyCRUD:
    def test_list_empty(self, client):
        r = client.get("/api/strategies/")
        assert r.status_code == 200
        assert r.json() == []

    def test_create(self, client):
        r = client.post("/api/strategies/", json=STRATEGY_BODY)
        assert r.status_code == 201
        body = r.json()
        assert body["name"] == "MES Scalper"
        assert body["symbol"] == "MES"
        assert "id" in body
        assert body["enabled"] is True

    def test_list_after_create(self, client):
        client.post("/api/strategies/", json=STRATEGY_BODY)
        r = client.get("/api/strategies/")
        assert r.status_code == 200
        assert len(r.json()) == 1

    def test_get_by_id(self, client):
        cr = client.post("/api/strategies/", json=STRATEGY_BODY)
        sid = cr.json()["id"]
        r = client.get(f"/api/strategies/{sid}")
        assert r.status_code == 200
        assert r.json()["id"] == sid

    def test_update(self, client):
        cr = client.post("/api/strategies/", json=STRATEGY_BODY)
        sid = cr.json()["id"]
        r = client.patch(f"/api/strategies/{sid}", json={"name": "Updated", "stop_ticks": 12})
        assert r.status_code == 200
        assert r.json()["name"] == "Updated"
        assert r.json()["stop_ticks"] == 12
        assert r.json()["symbol"] == "MES"  # unchanged

    def test_delete(self, client):
        cr = client.post("/api/strategies/", json=STRATEGY_BODY)
        sid = cr.json()["id"]
        r = client.delete(f"/api/strategies/{sid}")
        assert r.status_code == 204
        r = client.get(f"/api/strategies/{sid}")
        assert r.status_code == 404

    def test_get_nonexistent_returns_404(self, client):
        r = client.get("/api/strategies/00000000-0000-0000-0000-000000000000")
        assert r.status_code == 404

    def test_unauthenticated_returns_401(self):
        with _env():
            from app.services.api_gateway.main import create_app
            from app.services.api_gateway.routers import auth_router as ar
            from app.settings.base import get_root_settings

            get_root_settings.cache_clear()
            ar.reset_for_tests()
            app = create_app()
            with TestClient(app) as tc:
                r = tc.get("/api/strategies/")
                assert r.status_code == 401
            get_root_settings.cache_clear()

    def test_validation_missing_name(self, client):
        body = {k: v for k, v in STRATEGY_BODY.items() if k != "name"}
        r = client.post("/api/strategies/", json=body)
        assert r.status_code == 422

    def test_validation_stop_ticks_zero(self, client):
        body = {**STRATEGY_BODY, "stop_ticks": 0}
        r = client.post("/api/strategies/", json=body)
        assert r.status_code == 422
