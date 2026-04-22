"""Shared auth dependency: resolve the authenticated user from the bearer token.

Returns the ``AuthUser`` plus role so downstream routers can gate on role.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, Request

from app.services.auth import JwtService, TokenValidationError
from app.services.auth.stores import AuthUser, UserStore


async def require_user(request: Request) -> tuple[AuthUser, str]:
    settings = request.app.state.settings
    jwt_svc = JwtService(
        secret=settings.auth.jwt_secret.get_secret_value(),
        algorithm=settings.auth.jwt_algorithm,
        access_ttl_seconds=settings.auth.access_token_ttl_seconds,
        refresh_ttl_seconds=settings.auth.refresh_token_ttl_seconds,
    )
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = auth.removeprefix("Bearer ").strip()
    try:
        claims = jwt_svc.decode(token, expected_type="access")
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    store: UserStore = request.app.state.user_store
    user = await store.get_by_id(UUID(claims.sub))
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user, claims.role


async def require_admin(request: Request) -> tuple[AuthUser, str]:
    user, role = await require_user(request)
    if role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")
    return user, role
