# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - integration: full auth flow
# Author: TopStep AI Trader project - Date: 2026-04-21

"""End-to-end auth flow via FastAPI TestClient.

Hermetic: no DB, no Redis - uses the in-memory user store from the Step-3
auth router. Exercises register -> login -> me -> refresh -> logout + MFA.
"""

from __future__ import annotations

import base64
import os
from contextlib import contextmanager

import pyotp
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
        # Late imports so the env is set before Pydantic loads.
        from app.services.api_gateway.main import create_app
        from app.services.api_gateway.routers import auth_router as ar
        from app.settings.base import get_root_settings

        get_root_settings.cache_clear()
        ar.reset_for_tests()
        app = create_app()
        with TestClient(app) as tc:
            yield tc
        get_root_settings.cache_clear()


class TestAuthFlow:
    def test_register_login_me_refresh_logout(self, client):
        # Register
        r = client.post("/auth/register", json={"email": "bill@example.com", "password": "correct-horse-battery", "role": "trader"})
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["email"] == "bill@example.com"
        assert body["role"] == "trader"

        # Login
        r = client.post("/auth/login", json={"email": "bill@example.com", "password": "correct-horse-battery"})
        assert r.status_code == 200, r.text
        pair = r.json()
        access = pair["access_token"]
        refresh = pair["refresh_token"]

        # /me with bearer
        r = client.get("/auth/me", headers={"Authorization": f"Bearer {access}"})
        assert r.status_code == 200, r.text
        assert r.json()["email"] == "bill@example.com"

        # Refresh -> new pair
        r = client.post("/auth/refresh", json={"refresh_token": refresh})
        assert r.status_code == 200, r.text
        pair2 = r.json()
        assert pair2["access_token"] != access

        # Reuse of old refresh must fail (rotation)
        r = client.post("/auth/refresh", json={"refresh_token": refresh})
        assert r.status_code == 401

        # Logout with new refresh
        r = client.post("/auth/logout", json={"refresh_token": pair2["refresh_token"]})
        assert r.status_code == 204

        # After logout, that refresh is dead
        r = client.post("/auth/refresh", json={"refresh_token": pair2["refresh_token"]})
        assert r.status_code == 401

    def test_duplicate_register_rejected(self, client):
        p = {"email": "d@example.com", "password": "correct-horse-battery"}
        r1 = client.post("/auth/register", json=p)
        r2 = client.post("/auth/register", json=p)
        assert r1.status_code == 201
        assert r2.status_code == 409

    def test_bad_login(self, client):
        client.post("/auth/register", json={"email": "e@example.com", "password": "correct-horse-battery"})
        r = client.post("/auth/login", json={"email": "e@example.com", "password": "wrong"})
        assert r.status_code == 401
        r2 = client.post("/auth/login", json={"email": "nobody@example.com", "password": "any"})
        assert r2.status_code == 401

    def test_missing_bearer_rejected(self, client):
        r = client.get("/auth/me")
        assert r.status_code == 401

    def test_health_endpoints(self, client):
        assert client.get("/health/live").json()["status"] == "live"
        assert client.get("/health/ready").json()["status"] == "ready"
        deep = client.get("/health/deep").json()
        assert deep["status"] == "deep"
        assert deep["has_jwt_secret"] is True

    def test_security_headers_applied(self, client):
        r = client.get("/health/live")
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "DENY"
        assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert "Content-Security-Policy" in r.headers
        assert r.headers.get("X-Request-ID")  # auto-generated if not supplied

    def test_request_id_echoed(self, client):
        r = client.get("/health/live", headers={"X-Request-ID": "my-custom-rid"})
        assert r.headers.get("X-Request-ID") == "my-custom-rid"


class TestMfaFlow:
    def test_enroll_and_activate(self, client):
        r = client.post("/auth/register", json={"email": "m@example.com", "password": "correct-horse-battery"})
        assert r.status_code == 201
        r = client.post("/auth/login", json={"email": "m@example.com", "password": "correct-horse-battery"})
        access = r.json()["access_token"]

        r = client.post("/auth/mfa/enroll", headers={"Authorization": f"Bearer {access}"})
        assert r.status_code == 200
        secret = r.json()["secret_base32"]
        code = pyotp.TOTP(secret).now()

        r = client.post(
            f"/auth/mfa/activate?code={code}",
            headers={"Authorization": f"Bearer {access}"},
        )
        assert r.status_code == 204

        # Subsequent login requires MFA
        r = client.post("/auth/login", json={"email": "m@example.com", "password": "correct-horse-battery"})
        assert r.status_code == 401  # missing mfa

        r = client.post(
            "/auth/login",
            json={"email": "m@example.com", "password": "correct-horse-battery", "mfa_code": pyotp.TOTP(secret).now()},
        )
        assert r.status_code == 200

    def test_enroll_already_enabled(self, client):
        r = client.post("/auth/register", json={"email": "m2@example.com", "password": "correct-horse-battery"})
        r = client.post("/auth/login", json={"email": "m2@example.com", "password": "correct-horse-battery"})
        access = r.json()["access_token"]
        r = client.post("/auth/mfa/enroll", headers={"Authorization": f"Bearer {access}"})
        secret = r.json()["secret_base32"]
        client.post(f"/auth/mfa/activate?code={pyotp.TOTP(secret).now()}",
                    headers={"Authorization": f"Bearer {access}"})
        # Second enrollment is rejected
        r = client.post("/auth/mfa/enroll", headers={"Authorization": f"Bearer {access}"})
        assert r.status_code == 409
