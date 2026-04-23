# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - FastAPI API Gateway
# Author: TopStep AI Trader project - Date: 2026-04-21

"""FastAPI application factory.

The gateway:
* loads service settings at startup (fail-fast on missing env vars)
* wires CORS, security headers, request-id, structured logging
* exposes /health/{live,ready,deep}
* mounts service sub-routers (auth, risk, agents, etc. - progressive)
* protects /docs in production

Run (dev):
    uvicorn app.services.api_gateway.main:app --reload

Run (prod, via docker):
    uvicorn app.services.api_gateway.main:app --host 0.0.0.0 --port 8000 \\
        --workers 2 --proxy-headers
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.services.api_gateway.middleware import (
    RequestIdMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
    register_exception_handlers,
)
from app.settings import Environment, RootSettings, get_root_settings

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup + shutdown hooks."""
    settings = get_root_settings()
    app.state.settings = settings

    # Auth store binding — fail closed.
    #
    # TOPSTEP_AUTH_STORE must be set explicitly to "db" or "memory". No silent
    # default: a prior incident (see _extraction_reports/40_auth_store_wiring.md)
    # was caused by the gateway falling back to an empty in-memory store when
    # the env var was unset, so every login returned 401 regardless of
    # credentials. Failing closed makes misconfiguration loud at startup.
    import os

    from app.services.auth.stores import DbUserStore, InMemoryUserStore

    mode = os.environ.get("TOPSTEP_AUTH_STORE", "").strip().lower()
    if mode not in ("db", "memory"):
        raise RuntimeError(
            "TOPSTEP_AUTH_STORE must be set to 'db' or 'memory' "
            "(got %r). Configure it in .env, docker-compose.yml, or the test "
            "fixture — there is no safe default." % (mode or "<unset>")
        )

    if mode == "db":
        from app.persistence.session import AsyncSessionFactory, _ensure_bound

        _ensure_bound()
        app.state.user_store = DbUserStore(AsyncSessionFactory)
        log.info("auth_store=db")
    else:
        app.state.user_store = InMemoryUserStore()
        log.info("auth_store=in_memory")

    # --- WebSocket hub (Redis pub/sub fan-out) ----------------------------
    from app.services.api_gateway.ws.hub import ConnectionHub

    hub = ConnectionHub()
    try:
        import redis.asyncio as aioredis

        redis_client = aioredis.from_url(
            settings.redis.url.get_secret_value(),
            decode_responses=True,
        )
        await hub.start(redis_client)
        app.state.redis = redis_client
    except Exception:
        log.warning("redis_unavailable — WS hub running without Redis fan-out")
        app.state.redis = None
    app.state.ws_hub = hub

    # Wire hub into channel endpoints
    from app.services.api_gateway.ws import channels as ws_channels

    ws_channels.hub = hub

    # --- Kronos ML model (lazy-load, non-blocking) ----------------------
    from app.services.ml.kronos import _client_registry
    from app.services.ml.kronos.client import KronosClient
    from app.services.ml.kronos.cache import KronosCache
    from app.services.ml.kronos.evaluator import KronosEvaluator

    kronos_client = KronosClient()
    try:
        kronos_client.load_model()
    except Exception:
        log.warning(
            "kronos model load failed at startup — will retry on first request",
            exc_info=True,
        )
    app.state.kronos_client = kronos_client
    _client_registry["default"] = kronos_client

    # Cache: reuse the Redis client if available.
    app.state.kronos_cache = KronosCache(redis_client=app.state.redis)

    # Evaluator: use DB session factory if auth store is 'db'.
    evaluator_session = None
    if mode == "db":
        from app.persistence.session import AsyncSessionFactory

        evaluator_session = AsyncSessionFactory
    app.state.kronos_evaluator = KronosEvaluator(session_factory=evaluator_session)

    log.info(
        "gateway startup environment=%s cors=%s docs_protected=%s kronos_loaded=%s",
        settings.api_gateway.environment.value,
        settings.api_gateway.cors_allow_origins,
        settings.api_gateway.docs_protected_in_prod,
        kronos_client.is_loaded,
    )
    yield

    # --- Shutdown ---------------------------------------------------------
    await hub.stop()
    if app.state.redis:
        await app.state.redis.close()
    log.info("gateway shutdown")


def _docs_urls(settings: RootSettings) -> dict[str, str | None]:
    if (
        settings.api_gateway.environment is Environment.PRODUCTION
        and settings.api_gateway.docs_protected_in_prod
    ):
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


def create_app(settings: RootSettings | None = None) -> FastAPI:
    """Factory used by tests and by the Uvicorn entrypoint."""
    settings = settings or get_root_settings()

    app = FastAPI(
        title="TopStep AI Trader - API Gateway",
        description="Institutional-grade autonomous futures trading platform.",
        version="0.3.0",
        lifespan=lifespan,
        **_docs_urls(settings),
    )

    # --- CORS ---------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.api_gateway.cors_allow_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    # --- observability + security middleware --------------------------
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIdMiddleware)

    # --- global handlers ----------------------------------------------
    register_exception_handlers(app)

    # --- health endpoints ---------------------------------------------
    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "live"}

    @app.get("/health/ready", tags=["health"])
    async def ready(request: Request) -> dict[str, str]:
        # Ready means: settings loaded, middleware wired.
        # Deep-ready (DB + Redis reachable) lives on /health/deep.
        if not hasattr(request.app.state, "settings"):
            raise HTTPException(status_code=503, detail="settings not loaded")
        return {"status": "ready"}

    @app.get("/health/deep", tags=["health"])
    async def deep(request: Request) -> dict[str, str | bool]:
        # Deep health probes DB + Redis reachability. The probes themselves
        # are added when the DB/Redis clients are wired in later. For now
        # report what we know.
        s: RootSettings = request.app.state.settings
        return {
            "status": "deep",
            "environment": s.api_gateway.environment.value,
            "has_jwt_secret": True,
            "has_master_key": True,
        }

    @app.get("/", tags=["root"])
    async def root() -> dict[str, str]:
        return {
            "service": "topstep-ai-trader-gateway",
            "version": "0.3.0",
            "docs": settings.api_gateway.environment.value == Environment.DEVELOPMENT.value and "/docs" or "protected",
        }

    # --- sub-routers --------------------------------------------------
    from app.services.api_gateway.routers import (
        agents_router,
        auth_router,
        execution_router,
        risk_router,
    )
    from app.services.api_gateway.routers import (
        settings_router,
        strategies_router,
    )
    from app.services.api_gateway.routers import notifications_router
    from app.services.api_gateway.routers import ml_router

    app.include_router(auth_router.router, prefix="/auth", tags=["auth"])
    app.include_router(risk_router.router, prefix="/api/risk", tags=["risk"])
    app.include_router(execution_router.router, prefix="/api/execution", tags=["execution"])
    app.include_router(agents_router.router, prefix="/api/agents", tags=["agents"])
    app.include_router(strategies_router.router, prefix="/api/strategies", tags=["strategies"])
    app.include_router(settings_router.router, prefix="/api/settings", tags=["settings"])
    app.include_router(notifications_router.router, prefix="/api/notifications", tags=["notifications"])
    app.include_router(ml_router.router, prefix="/api/ml", tags=["ml"])

    # --- WebSocket channels (no prefix — paths include /ws/) -----------
    from app.services.api_gateway.ws.channels import ws_router

    app.include_router(ws_router, tags=["websocket"])

    return app


# Uvicorn entrypoint
app = create_app()
