# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 → Step 4A Phase 1e (store abstraction)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Auth router.

Refactored in Step 4A to read/write through a ``UserStore`` bound on
``app.state.user_store`` at startup. Two concrete stores ship:

* ``InMemoryUserStore`` — used by tests and by local dev without PostgreSQL.
* ``DbUserStore`` — repository-backed production adapter.

The HTTP contract is unchanged from Step 3 — tests that drove the in-memory
store continue to pass.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict

from app.contracts.auth import (
    LoginCredentials,
    MfaEnrollment,
    RefreshRequest,
    RegisterCredentials,
    TokenPair,
    UserPublic,
)
from app.services.auth import (
    JwtService,
    MfaService,
    PasswordService,
    TokenValidationError,
)
from app.services.auth.stores import InMemoryUserStore, UserStore


router = APIRouter()


# ---------------------------------------------------------------------------
# Store binding — module-level default so tests can call reset_for_tests().
# create_app() binds the production ``DbUserStore`` via ``app.state.user_store``
# at startup. When ``app.state.user_store`` is not set (e.g. a bare TestClient
# on the router without create_app), we fall back to this module-level store.
# ---------------------------------------------------------------------------


_DEFAULT_STORE: UserStore = InMemoryUserStore()


def reset_for_tests() -> UserStore:
    """Reset the module-level default store.

    Tests call this between each test to start from a clean slate. Returns the
    fresh store so tests can also bind it onto ``app.state.user_store`` if they
    want.
    """
    global _DEFAULT_STORE
    _DEFAULT_STORE = InMemoryUserStore()
    return _DEFAULT_STORE


def _store(request: Request) -> UserStore:
    s = getattr(request.app.state, "user_store", None)
    if s is None:
        return _DEFAULT_STORE
    return s


# ---------------------------------------------------------------------------
# Dependency providers
# ---------------------------------------------------------------------------


def _settings(request: Request):
    return request.app.state.settings


def _password(request: Request) -> PasswordService:
    s = _settings(request)
    return PasswordService(cost=s.auth.bcrypt_cost)


def _jwt(request: Request) -> JwtService:
    s = _settings(request)
    return JwtService(
        secret=s.auth.jwt_secret.get_secret_value(),
        algorithm=s.auth.jwt_algorithm,
        access_ttl_seconds=s.auth.access_token_ttl_seconds,
        refresh_ttl_seconds=s.auth.refresh_token_ttl_seconds,
    )


def _mfa() -> MfaService:
    return MfaService()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def register(
    creds: RegisterCredentials,
    request: Request,
    pw: PasswordService = Depends(_password),
) -> UserPublic:
    store = _store(request)
    if await store.get_by_email(creds.email) is not None:
        raise HTTPException(status_code=409, detail="email already registered")
    user = await store.create(
        email=creds.email,
        password_hash=pw.hash(creds.password.get_secret_value()),
        role=creds.role,
    )
    return UserPublic(
        id=user.id,
        email=user.email,
        role=user.role,
        mfa_enabled=user.mfa_enabled,
        created_at=user.created_at,
    )


@router.post("/login", response_model=TokenPair)
async def login(
    creds: LoginCredentials,
    request: Request,
    pw: PasswordService = Depends(_password),
    jwt_svc: JwtService = Depends(_jwt),
    mfa: MfaService = Depends(_mfa),
) -> TokenPair:
    store = _store(request)
    user = await store.get_by_email(creds.email)
    if user is None or not pw.verify(creds.password.get_secret_value(), user.password_hash):
        if user is not None:
            await store.record_failed_login(user.id)
        raise HTTPException(status_code=401, detail="invalid credentials")

    if user.mfa_enabled:
        if not creds.mfa_code or not mfa.verify(user.mfa_secret or "", creds.mfa_code):
            raise HTTPException(status_code=401, detail="MFA required or invalid")

    await store.stamp_login(user.id)
    pair = jwt_svc.mint_pair(user_id=user.id, role=user.role)
    refresh_claims = jwt_svc.decode(pair.refresh_token, expected_type="refresh")
    await store.add_refresh_jti(user.id, refresh_claims.jti)
    return pair


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    req: RefreshRequest,
    request: Request,
    jwt_svc: JwtService = Depends(_jwt),
) -> TokenPair:
    store = _store(request)
    try:
        claims = jwt_svc.decode(req.refresh_token.get_secret_value(), expected_type="refresh")
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    user_id = UUID(claims.sub)
    user = await store.get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    if not await store.has_refresh_jti(user_id, claims.jti):
        # Rotation enforced: unknown jti → possible theft, revoke everything.
        await store.clear_refresh_jtis(user_id)
        raise HTTPException(status_code=401, detail="refresh token revoked")

    await store.remove_refresh_jti(user_id, claims.jti)
    pair = jwt_svc.mint_pair(user_id=user.id, role=user.role)
    new_claims = jwt_svc.decode(pair.refresh_token, expected_type="refresh")
    await store.add_refresh_jti(user_id, new_claims.jti)
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    req: RefreshRequest,
    request: Request,
    jwt_svc: JwtService = Depends(_jwt),
):
    store = _store(request)
    try:
        claims = jwt_svc.decode(req.refresh_token.get_secret_value(), expected_type="refresh")
    except TokenValidationError:
        return  # logout is idempotent — unknown tokens are silently OK
    user_id = UUID(claims.sub)
    user = await store.get_by_id(user_id)
    if user is not None:
        await store.remove_refresh_jti(user_id, claims.jti)


async def _current_user(request: Request, jwt_svc: JwtService):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = auth.removeprefix("Bearer ").strip()
    try:
        claims = jwt_svc.decode(token, expected_type="access")
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    store = _store(request)
    user = await store.get_by_id(UUID(claims.sub))
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user, claims.role


@router.get("/me", response_model=UserPublic)
async def me(request: Request, jwt_svc: JwtService = Depends(_jwt)) -> UserPublic:
    user, _role = await _current_user(request, jwt_svc)
    return UserPublic(
        id=user.id,
        email=user.email,
        role=user.role,
        mfa_enabled=user.mfa_enabled,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


@router.post("/mfa/enroll", response_model=MfaEnrollment)
async def mfa_enroll(
    request: Request,
    jwt_svc: JwtService = Depends(_jwt),
    mfa: MfaService = Depends(_mfa),
) -> MfaEnrollment:
    user, _role = await _current_user(request, jwt_svc)
    if user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA already enabled")
    enrollment = mfa.enrollment(email=user.email)
    store = _store(request)
    await store.set_mfa_secret(user.id, enrollment.secret_base32)
    return enrollment


@router.post("/mfa/activate", status_code=status.HTTP_204_NO_CONTENT)
async def mfa_activate(
    code: str,
    request: Request,
    jwt_svc: JwtService = Depends(_jwt),
    mfa: MfaService = Depends(_mfa),
):
    user, _role = await _current_user(request, jwt_svc)
    if user.mfa_secret is None:
        raise HTTPException(status_code=400, detail="MFA not enrolled")
    if not mfa.verify(user.mfa_secret, code):
        raise HTTPException(status_code=401, detail="invalid MFA code")
    store = _store(request)
    await store.activate_mfa(user.id)


class BackupCodesResponse(BaseModel):
    """10 single-use backup codes for MFA recovery."""

    model_config = ConfigDict(extra="forbid")
    codes: list[str]


@router.post("/mfa/backup-codes", response_model=BackupCodesResponse)
async def generate_backup_codes(
    code: str,
    request: Request,
    jwt_svc: JwtService = Depends(_jwt),
    mfa: MfaService = Depends(_mfa),
) -> BackupCodesResponse:
    """Generate 10 single-use backup codes. Requires a valid TOTP code to prove
    the user has their authenticator app configured. Replaces any existing codes."""
    import secrets

    user, _role = await _current_user(request, jwt_svc)
    if not user.mfa_enabled or not user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA must be enabled first")
    if not mfa.verify(user.mfa_secret, code):
        raise HTTPException(status_code=401, detail="invalid MFA code")

    # Generate 10 codes: 8 chars, alphanumeric, easy to type
    codes = [secrets.token_hex(4).upper() for _ in range(10)]

    # Store them (in the user store) — format: comma-separated, hashed
    # For now store plaintext in the in-memory store; DB store will hash them
    store = _store(request)
    await store.set_backup_codes(user.id, codes)

    return BackupCodesResponse(codes=codes)
