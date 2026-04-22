# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - POST /api/execution/manual endpoint tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for POST /api/execution/manual.

Tests verify:
1. Auth gating (no token → 401)
2. Validation (missing fields, bad values → 422)
3. Request model shape and constraints
4. Pipeline submit_manual (unit-tested separately in test_order_pipeline.py)

Note: full end-to-end tests (auth → DB → pipeline → response) require a live
database and are deferred to the integration suite. These unit tests verify the
HTTP contract without DB access.
"""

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


MANUAL_ORDER_BODY = {
    "symbol": "ES",
    "direction": "long",
    "contracts": 1,
    "entry_price": "5100.25",
    "stop_ticks": 20,
    "take_profit_ticks": 40,
    "reason": "test manual order",
}


@pytest.fixture
def client():
    with _env():
        from app.services.api_gateway.main import create_app
        from app.services.api_gateway.routers import auth_router as ar
        from app.settings.base import get_root_settings

        get_root_settings.cache_clear()
        ar.reset_for_tests()
        app = create_app()
        with TestClient(app) as tc:
            yield tc
        get_root_settings.cache_clear()


def _get_token(tc, email="t@t.com", role="trader"):
    tc.post("/auth/register", json={
        "email": email, "password": "correct-horse-battery", "role": role,
    })
    r = tc.post("/auth/login", json={
        "email": email, "password": "correct-horse-battery",
    })
    return r.json()["access_token"]


# --- Auth gating --------------------------------------------------------

class TestManualEndpointAuth:
    def test_no_token_returns_401(self, client):
        r = client.post("/api/execution/manual", json=MANUAL_ORDER_BODY)
        assert r.status_code == 401

    def test_invalid_token_returns_401(self, client):
        r = client.post(
            "/api/execution/manual",
            json=MANUAL_ORDER_BODY,
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert r.status_code == 401

    def test_expired_bearer_format_returns_401(self, client):
        r = client.post(
            "/api/execution/manual",
            json=MANUAL_ORDER_BODY,
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        assert r.status_code == 401


# --- Validation tests (Pydantic request model) --------------------------

class TestManualEndpointValidation:
    def test_missing_symbol(self, client):
        token = _get_token(client)
        body = {k: v for k, v in MANUAL_ORDER_BODY.items() if k != "symbol"}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_zero_contracts_rejected(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "contracts": 0}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_negative_contracts_rejected(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "contracts": -1}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_negative_entry_price_rejected(self):
        """Negative entry_price is rejected by Pydantic validation.
        Tested at the model level to avoid Decimal JSON serialization issues
        in the 422 error response."""
        from app.services.api_gateway.routers.execution_router import ManualOrderRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="entry_price"):
            ManualOrderRequest(**{**MANUAL_ORDER_BODY, "entry_price": "-100"})

    def test_invalid_direction_rejected(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "direction": "sideways"}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_mfa_code_format_validated(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "mfa_code": "abc"}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_reason_too_long_rejected(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "reason": "x" * 501}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422

    def test_extra_fields_rejected(self, client):
        token = _get_token(client)
        body = {**MANUAL_ORDER_BODY, "unknown_field": "value"}
        r = client.post(
            "/api/execution/manual",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 422


# --- Request model unit tests -------------------------------------------

class TestManualOrderRequestModel:
    """Direct Pydantic model validation (no HTTP needed)."""

    def test_valid_body(self):
        from app.services.api_gateway.routers.execution_router import ManualOrderRequest

        req = ManualOrderRequest(**MANUAL_ORDER_BODY)
        assert req.symbol == "ES"
        assert req.direction == "long"
        assert req.contracts == 1
        assert req.reason == "test manual order"

    def test_default_reason(self):
        from app.services.api_gateway.routers.execution_router import ManualOrderRequest

        body = {k: v for k, v in MANUAL_ORDER_BODY.items() if k != "reason"}
        req = ManualOrderRequest(**body)
        assert req.reason == "manual order"

    def test_mfa_code_optional(self):
        from app.services.api_gateway.routers.execution_router import ManualOrderRequest

        req = ManualOrderRequest(**MANUAL_ORDER_BODY)
        assert req.mfa_code is None

    def test_mfa_code_valid_format(self):
        from app.services.api_gateway.routers.execution_router import ManualOrderRequest

        req = ManualOrderRequest(**{**MANUAL_ORDER_BODY, "mfa_code": "123456"})
        assert req.mfa_code == "123456"


# --- Response model unit tests ------------------------------------------

class TestManualOrderResponseModel:
    def test_response_shape(self):
        from app.services.api_gateway.routers.execution_router import (
            ConstitutionalVerdictResponse,
            EnsembleDecisionResponse,
            ManualOrderResponse,
            RoutingResultResponse,
        )

        resp = ManualOrderResponse(
            status="filled",
            placed=True,
            vetoes=[],
            ensemble_decision=EnsembleDecisionResponse(
                direction="long",
                confidence_100=100,
                tier="normal",
                size_contracts=1,
                rationale="manual_order:human_decision",
            ),
            constitutional_verdict=ConstitutionalVerdictResponse(
                approved=True,
                violations=[],
                notes="all clear",
            ),
            routing_result=RoutingResultResponse(
                status="approved_and_filled",
                vetoes=[],
                order_id="some-uuid",
                broker_order_id="paper-123",
            ),
        )
        assert resp.placed is True
        assert resp.status == "filled"

    def test_vetoed_response_shape(self):
        from app.services.api_gateway.routers.execution_router import (
            ConstitutionalVerdictResponse,
            EnsembleDecisionResponse,
            ManualOrderResponse,
        )

        resp = ManualOrderResponse(
            status="constitutional_vetoed",
            placed=False,
            vetoes=["constitutional:no_revenge_trading:hard_block"],
            ensemble_decision=EnsembleDecisionResponse(
                direction="long",
                confidence_100=100,
                tier="normal",
                size_contracts=1,
                rationale="manual_order:human_decision",
            ),
            constitutional_verdict=ConstitutionalVerdictResponse(
                approved=False,
                violations=[{
                    "principle_id": "no_revenge_trading",
                    "severity": "hard_block",
                    "reasoning": "two prior losers",
                }],
                notes="blocked",
            ),
            routing_result=None,
        )
        assert resp.placed is False
        assert len(resp.vetoes) == 1
