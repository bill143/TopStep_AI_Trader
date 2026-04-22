# 09 — Key rotation

Systems that store encrypted secrets need a rotation story. This covers three keys:

* **`JWT_SECRET`** — HMAC secret for signing tokens.
* **`MASTER_ENCRYPTION_KEY`** — 32-byte AES-256-GCM master for the broker-key vault.
* **Per-user MFA secrets** — generated fresh per enrollment; rotation is a full re-enrollment.

## 1. JWT secret rotation

JWT rotation invalidates every active session. Do it during a maintenance window.

```bash
# 1. generate new
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 2. update .env (prod) / secret store
#    — leave the OLD value around as JWT_SECRET_OLD for a dual-verify window if you need one.

# 3. roll the API containers
docker compose up -d --no-deps --build api

# 4. every user re-logs in. Old tokens fail validation immediately.
```

Step-4 dual-verify mode (accepting both old and new secrets during a transition window) lives in `JwtService` once the class ships an `accepted_secrets: list[str]` option — planned for Step 4.

## 2. Master encryption key rotation

This is the sensitive one. Procedure:

1. Kill-switch the system (stop new orders).
2. Generate new master key.
3. Decrypt every `api_keys_encrypted` row with the old key (in memory), re-encrypt with the new key, write back.
4. Swap `MASTER_ENCRYPTION_KEY` in the secret store.
5. Restart API containers.
6. Re-arm kill-switch.
7. Verify a canary order via paper sim.

Code skeleton for step 3 (Step-4 utility):

```python
from app.services.auth.vault import ApiKeyVault

old_vault = ApiKeyVault(old_master_b64)
new_vault = ApiKeyVault(new_master_b64)

for row in session.execute(select(EncryptedApiKeyRow)).scalars():
    plaintext = old_vault.decrypt(row.to_contract())
    new_record = new_vault.encrypt(StoreApiKeyRequest(
        broker=row.broker, api_key=SecretStr(plaintext.api_key),
        api_secret=SecretStr(plaintext.api_secret) if plaintext.api_secret else None,
        account_id=row.account_id, label=row.label,
    ))
    row.apply(new_record)
session.commit()
```

Do **not** log plaintext at any stage.

## 3. Per-user MFA rotation

* User navigates to **Settings → Security → MFA**.
* Hits **Re-enroll MFA**.
* Existing MFA is kept active until the new one is verified with a fresh 6-digit code.
* On activation the old secret is purged and the new one replaces it.

## Cadence

| Key | Rotation cadence |
|---|---|
| JWT_SECRET | **90 days** (or on any suspicion of leak — same day) |
| MASTER_ENCRYPTION_KEY | **180 days** (or immediately on suspected leak) |
| MFA per-user | user-driven (or forced if compromised) |

## Audit

Every rotation writes an entry to the audit log (`compliance/topstep_audit_log.py`) with `kind=system_note`, payload `{"event":"key_rotation","key":"JWT|MASTER|MFA", "actor":"<email>"}`. Audit trail retention is 2 years.
