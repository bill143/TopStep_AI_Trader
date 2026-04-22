# API Health & UI Reachability Results — 2026-04-21

## API Health Endpoints

| Endpoint | Status | Response |
|---|---|---|
| `GET /health/live` | 200 | `{"status":"live"}` |
| `GET /health/ready` | 200 | `{"status":"ready"}` |
| `GET /health/deep` | 200 | `{"status":"deep","environment":"development","has_jwt_secret":true,"has_master_key":true}` |

## UI Reachability

| Endpoint | Status | Notes |
|---|---|---|
| `GET http://localhost:3000` | 307 | Redirects to `/dashboard` (correct behavior — root page calls `redirect('/dashboard')`) |

## Security Headers (UI)

```
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: accelerometer=(), camera=(), geolocation=(), microphone=(), payment=()
```

All headers present as configured in `next.config.mjs`.
