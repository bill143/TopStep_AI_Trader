# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - JWT expiry alignment regression test
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Regression test: ACCESS_TOKEN_TTL_SECONDS and JWT_ACCESS_EXPIRY_MINUTES
must produce consistent access token TTL values.

Bug context (40_auth_store_wiring.md):
  The .env had JWT_ACCESS_EXPIRY_MINUTES=30 but the code read
  ACCESS_TOKEN_TTL_SECONDS with a default of 900. The operator thought
  they were getting 30-minute tokens but got 15-minute tokens. Fixed by
  reading both env vars with ACCESS_TOKEN_TTL_SECONDS taking priority.
"""

from __future__ import annotations

import base64
import os
from contextlib import contextmanager

import pytest


@contextmanager
def _env(**overrides):
    prev = dict(os.environ)
    # Minimal required vars
    os.environ["JWT_SECRET"] = "x" * 64
    os.environ["MASTER_ENCRYPTION_KEY"] = base64.b64encode(b"\x01" * 32).decode()
    # Clear any TTL vars before setting overrides
    for k in ("ACCESS_TOKEN_TTL_SECONDS", "JWT_ACCESS_EXPIRY_MINUTES",
              "REFRESH_TOKEN_TTL_SECONDS", "JWT_REFRESH_EXPIRY_DAYS"):
        os.environ.pop(k, None)
    os.environ.update(overrides)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(prev)


class TestJwtExpiryAlignment:
    def test_default_is_900_seconds(self):
        """With no TTL env vars, default is 900s (15 min)."""
        with _env():
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.access_token_ttl_seconds == 900

    def test_access_token_ttl_seconds_takes_priority(self):
        """ACCESS_TOKEN_TTL_SECONDS overrides everything."""
        with _env(ACCESS_TOKEN_TTL_SECONDS="1800"):
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.access_token_ttl_seconds == 1800

    def test_jwt_access_expiry_minutes_converted(self):
        """JWT_ACCESS_EXPIRY_MINUTES=30 → 1800 seconds."""
        with _env(JWT_ACCESS_EXPIRY_MINUTES="30"):
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.access_token_ttl_seconds == 1800

    def test_ttl_seconds_wins_over_minutes(self):
        """If both are set, ACCESS_TOKEN_TTL_SECONDS wins."""
        with _env(ACCESS_TOKEN_TTL_SECONDS="600", JWT_ACCESS_EXPIRY_MINUTES="30"):
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.access_token_ttl_seconds == 600

    def test_jwt_refresh_expiry_days_converted(self):
        """JWT_REFRESH_EXPIRY_DAYS=7 → 604800 seconds."""
        with _env(JWT_REFRESH_EXPIRY_DAYS="7"):
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.refresh_token_ttl_seconds == 604800

    def test_refresh_ttl_seconds_wins_over_days(self):
        with _env(REFRESH_TOKEN_TTL_SECONDS="3600", JWT_REFRESH_EXPIRY_DAYS="7"):
            from app.settings.base import AuthSettings
            s = AuthSettings.from_env()
            assert s.refresh_token_ttl_seconds == 3600

    def test_token_pair_expires_in_matches_config(self):
        """The TokenPair.expires_in_seconds must match the configured TTL."""
        with _env(JWT_ACCESS_EXPIRY_MINUTES="30"):
            from app.settings.base import AuthSettings
            from app.services.auth import JwtService
            from uuid import uuid4

            s = AuthSettings.from_env()
            svc = JwtService(
                secret=s.jwt_secret.get_secret_value(),
                access_ttl_seconds=s.access_token_ttl_seconds,
                refresh_ttl_seconds=s.refresh_token_ttl_seconds,
            )
            pair = svc.mint_pair(user_id=uuid4(), role="trader")
            assert pair.expires_in_seconds == 1800  # 30 minutes
