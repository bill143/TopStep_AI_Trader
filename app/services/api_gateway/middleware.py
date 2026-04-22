# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2/4 - security + observability middleware
# Author: TopStep AI Trader project - Date: 2026-04-21

"""FastAPI middleware:

* request-id injection (X-Request-ID)
* security headers (HSTS, CSP, X-Frame-Options, X-Content-Type-Options,
  Referrer-Policy, Permissions-Policy)
* structured request/response logging
* global exception handler that never leaks internals
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

log = logging.getLogger(__name__)

_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "accelerometer=(), camera=(), geolocation=(), microphone=(), payment=()",
    # CSP tuned for our React/Next UI + self-served API; tighten further per deploy.
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "connect-src 'self' ws: wss:; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    ),
    # HSTS is only appended when the request is HTTPS; added dynamically below.
}


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Inject X-Request-ID into every response; generate if absent."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply security headers (including HSTS when scheme is https)."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.scheme == "https":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains; preload",
            )
        return response


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Emit structured logs on every request/response."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        start = time.perf_counter()
        rid = getattr(request.state, "request_id", "-")
        try:
            response = await call_next(request)
        except Exception:
            log.exception(
                "request_error rid=%s method=%s path=%s",
                rid, request.method, request.url.path,
            )
            raise
        duration_ms = int((time.perf_counter() - start) * 1000)
        log.info(
            "request rid=%s method=%s path=%s status=%s duration_ms=%s client=%s",
            rid, request.method, request.url.path, response.status_code,
            duration_ms, request.client.host if request.client else "-",
        )
        return response


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers that never leak stack traces to clients."""
    from fastapi.exceptions import RequestValidationError, HTTPException

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        rid = getattr(request.state, "request_id", "-")
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.status_code, "message": exc.detail, "request_id": rid}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        rid = getattr(request.state, "request_id", "-")
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": 422,
                    "message": "validation error",
                    "details": exc.errors(),
                    "request_id": rid,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", "-")
        log.exception("unhandled_exception rid=%s path=%s", rid, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": "internal server error", "request_id": rid}},
        )
