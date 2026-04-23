"""Test that API lifespan initializes Kronos client, cache, and evaluator.

These tests spin up a fresh FastAPI app with TestClient to verify that
the lifespan hook correctly wires Kronos services into app.state and
the module-level _client_registry.

Note: We set env vars at the OS level BEFORE importing the gateway module,
because main.py has a module-level ``app = create_app()`` that reads settings
on first import.
"""

from __future__ import annotations

import os

# Set env vars before ANY app import — the module-level app = create_app()
# in main.py fires on first import and needs these.
os.environ.setdefault("TOPSTEP_AUTH_STORE", "memory")
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-lifespan-tests-32ch")
os.environ.setdefault("MASTER_ENCRYPTION_KEY", "XnP+6vWuUhmfXVxjKZqwHeOmys6vKv498RLX6G5NNm4=")
os.environ.setdefault("ENVIRONMENT", "development")

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """Clear the lru_cache on get_root_settings between tests."""
    from app.settings import get_root_settings
    get_root_settings.cache_clear()
    yield
    get_root_settings.cache_clear()


def _make_app():
    """Create a fresh app instance (avoids the module-level singleton)."""
    from app.services.api_gateway.main import create_app
    return create_app()


@patch("app.services.ml.kronos.client.KronosClient.load_model")
def test_lifespan_sets_kronos_client(mock_load):
    """After startup, app.state.kronos_client must be a KronosClient."""
    from app.services.ml.kronos.client import KronosClient

    app = _make_app()
    with TestClient(app):
        assert hasattr(app.state, "kronos_client")
        assert isinstance(app.state.kronos_client, KronosClient)
        mock_load.assert_called_once()


@patch("app.services.ml.kronos.client.KronosClient.load_model")
def test_lifespan_populates_client_registry(mock_load):
    """The module-level _client_registry must have 'default' set."""
    from app.services.ml.kronos import _client_registry

    app = _make_app()
    with TestClient(app):
        assert "default" in _client_registry
        assert _client_registry["default"] is app.state.kronos_client


@patch("app.services.ml.kronos.client.KronosClient.load_model")
def test_lifespan_sets_kronos_cache(mock_load):
    """After startup, app.state.kronos_cache must be a KronosCache."""
    from app.services.ml.kronos.cache import KronosCache

    app = _make_app()
    with TestClient(app):
        assert hasattr(app.state, "kronos_cache")
        assert isinstance(app.state.kronos_cache, KronosCache)


@patch("app.services.ml.kronos.client.KronosClient.load_model")
def test_lifespan_sets_kronos_evaluator(mock_load):
    """After startup, app.state.kronos_evaluator must be a KronosEvaluator."""
    from app.services.ml.kronos.evaluator import KronosEvaluator

    app = _make_app()
    with TestClient(app):
        assert hasattr(app.state, "kronos_evaluator")
        assert isinstance(app.state.kronos_evaluator, KronosEvaluator)


@patch(
    "app.services.ml.kronos.client.KronosClient.load_model",
    side_effect=RuntimeError("HF download failed"),
)
def test_lifespan_survives_kronos_load_failure(mock_load):
    """If model loading fails, the gateway should still start (degraded mode)."""
    app = _make_app()
    with TestClient(app) as client:
        resp = client.get("/health/live")
        assert resp.status_code == 200
        # Client is set but not loaded.
        assert hasattr(app.state, "kronos_client")
        assert not app.state.kronos_client.is_loaded
