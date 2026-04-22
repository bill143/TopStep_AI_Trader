# Step 4B-2 Milestone 7: MFA Page — TOTP Setup Flow

**Status:** COMPLETE  
**Date:** 2026-04-22  
**TypeScript:** Clean (0 errors)  
**Tests:** 695 total passing, 0 regressions

## What Shipped

### Backend

- `POST /auth/mfa/backup-codes?code=XXXXXX` — generates 10 single-use backup codes. Requires valid TOTP code to prove authenticator ownership. Returns `{"codes": ["ABCD1234", ...]}`.
- Added `set_backup_codes()` to `UserStore` abstract interface (default no-op).
- Added `BackupCodesResponse` Pydantic model to auth router.

### Frontend — `/mfa` page (5-step flow)

| Step | UI | API |
|------|-----|-----|
| 1. Start | Info + "Begin Setup" button | — |
| 2. Scan | QR code (via `qrcode.react`) + manual secret display | `POST /auth/mfa/enroll` |
| 3. Verify | 6-digit TOTP input | `POST /auth/mfa/activate?code=X` |
| 4. Backup | "Generate Backup Codes" + TOTP re-entry | `POST /auth/mfa/backup-codes?code=X` |
| 5. Done | 10 codes displayed in grid + "Continue to Dashboard" | — |

### MFA enforcement

Login already enforces MFA for all roles when `mfa_enabled=true` (existing at auth_router.py:145-147). Admin role specifically requires MFA for:
- Live mode toggle (execution_router.py)
- Kill switch operations (risk_router.py)
- Manual orders in live mode (execution_router.py)

### Dependencies

- Added `qrcode.react@4` to frontend `package.json`.

## Files Changed

- `app/services/api_gateway/routers/auth_router.py` — added backup-codes endpoint + model
- `app/services/auth/stores.py` — added `set_backup_codes()` to abstract UserStore
- `app/ui/src/app/(auth)/mfa/page.tsx` — replaced scaffold with full 5-step TOTP flow
- `app/ui/package.json` — added qrcode.react
