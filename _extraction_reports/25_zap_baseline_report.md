# OWASP ZAP Baseline Report — 2026-04-21

## Scan Configuration
- Tool: ZAP (ghcr.io/zaproxy/zaproxy:stable)
- Target: http://topstep-api:8000 (via Docker network)
- Mode: Baseline (passive scan)
- URLs scanned: 3

## Results Summary

| Severity | Count |
|---|---|
| **FAIL (High)** | 0 |
| **WARN (Medium)** | 2 |
| **INFO** | 0 |
| **PASS** | 65 |

## Medium Findings (Triage)

### 1. Storable and Cacheable Content [10049] — 3 URLs

**URLs:** `/`, `/robots.txt`, `/sitemap.xml`

**Triage:** LOW RISK. These are public API endpoints (health check root, 404 pages).
No sensitive data is exposed. The API does not serve user-specific content without
authentication. Adding `Cache-Control: no-store` to API responses is a Step 4 hardening
task but not a security blocker.

### 2. Cross-Origin-Resource-Policy Header Missing [90004] — 1 URL

**URL:** `/`

**Triage:** LOW RISK. CORP header prevents cross-origin embedding of responses.
The API is not serving embeddable resources (images, scripts). CORS is already
configured to restrict origins. Adding CORP header is a Step 4 hardening task.

## Notable PASS Items
- Anti-clickjacking Header (X-Frame-Options) ✓
- X-Content-Type-Options ✓
- Content Security Policy ✓
- No JS vulnerabilities detected ✓
- No information leakage ✓
- No authentication weaknesses ✓
- No XSS vectors ✓

## Verdict: PASS
- 0 high-severity findings
- 2 medium findings (triaged as low-risk, hardening backlog for Step 4)
