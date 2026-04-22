# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - JWT service tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""JWT service tests - access + refresh minting, decoding, validation."""

from __future__ import annotations

import time
from uuid import uuid4

import pytest

from app.services.auth.jwt_service import JwtService, TokenValidationError


SECRET = "x" * 64  # 64-byte dev secret


class TestJwtService:
    def test_mints_access_and_refresh(self):
        svc = JwtService(secret=SECRET)
        pair = svc.mint_pair(user_id=uuid4(), role="trader")
        assert pair.access_token
        assert pair.refresh_token
        assert pair.access_token != pair.refresh_token

    def test_decode_access(self):
        svc = JwtService(secret=SECRET)
        uid = uuid4()
        tok = svc.mint_access(user_id=uid, role="admin")
        claims = svc.decode(tok, expected_type="access")
        assert claims.sub == str(uid)
        assert claims.role == "admin"
        assert claims.type == "access"

    def test_decode_refresh(self):
        svc = JwtService(secret=SECRET)
        tok, jti = svc.mint_refresh(user_id=uuid4(), role="viewer")
        claims = svc.decode(tok, expected_type="refresh")
        assert claims.jti == jti
        assert claims.type == "refresh"

    def test_type_enforcement(self):
        svc = JwtService(secret=SECRET)
        access = svc.mint_access(user_id=uuid4(), role="trader")
        with pytest.raises(TokenValidationError):
            svc.decode(access, expected_type="refresh")

    def test_bad_signature_rejected(self):
        s1 = JwtService(secret=SECRET)
        s2 = JwtService(secret="y" * 64)
        tok = s1.mint_access(user_id=uuid4(), role="trader")
        with pytest.raises(TokenValidationError):
            s2.decode(tok)

    def test_issuer_enforcement(self):
        s1 = JwtService(secret=SECRET, issuer="svc-a")
        s2 = JwtService(secret=SECRET, issuer="svc-b")
        tok = s1.mint_access(user_id=uuid4(), role="trader")
        with pytest.raises(TokenValidationError):
            s2.decode(tok)

    def test_short_secret_rejected(self):
        with pytest.raises(ValueError):
            JwtService(secret="short")

    def test_bad_algorithm_rejected(self):
        with pytest.raises(ValueError):
            JwtService(secret=SECRET, algorithm="HS123")

    def test_zero_ttl_rejected(self):
        with pytest.raises(ValueError):
            JwtService(secret=SECRET, access_ttl_seconds=0)

    def test_refresh_shorter_than_access_rejected(self):
        with pytest.raises(ValueError):
            JwtService(secret=SECRET, access_ttl_seconds=900, refresh_ttl_seconds=60)

    def test_access_ttl_default(self):
        svc = JwtService(secret=SECRET)
        assert svc.access_ttl == 900
        assert svc.refresh_ttl == 604800

    def test_different_jtis_per_mint(self):
        svc = JwtService(secret=SECRET)
        uid = uuid4()
        tok_a, jti_a = svc.mint_refresh(user_id=uid, role="trader")
        tok_b, jti_b = svc.mint_refresh(user_id=uid, role="trader")
        assert jti_a != jti_b

    def test_malformed_token_rejected(self):
        svc = JwtService(secret=SECRET)
        with pytest.raises(TokenValidationError):
            svc.decode("not-a-jwt")
