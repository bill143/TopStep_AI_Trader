# 19 — Security Scan — SCHEDULED (not executed in Step 3 session)

**Status:** scaffolded, **not executed in this session**.

## Why not executed

OWASP ZAP baseline scan requires:

1. A running HTTP service to point ZAP at — requires `docker compose up` which requires the Docker daemon (not running on this machine; see `18_load_test_results.md`).
2. ZAP installed (Docker image `owasp/zap2docker-stable` or local install).

## What ships in Step 3

* `.github/workflows/security.yml` with three always-active scans:
  * `pip-audit` against `requirements.txt` (runs in CI every push).
  * `npm audit` against `app/ui/package.json` (runs in CI every push).
  * `trivy` container scan of the built API image (runs in CI every push).
  * `detect-secrets` scan across the repo (runs in CI every push + pre-commit hook).

* `docs/architecture/OWASP_COMPLIANCE.md` — per-control mapping of all 10 OWASP Top-10 categories to implemented code with file paths.

## How to run the ZAP baseline scan once Docker is live

```bash
# 1. Start the stack.
docker compose up -d --build

# 2. Run ZAP baseline scan.
docker run -v "$(pwd)/_extraction_reports:/zap/wrk:rw" --rm \
  owasp/zap2docker-stable zap-baseline.py \
  -t http://host.docker.internal:8000 \
  -r zap_baseline_report.html

# 3. Copy results
cp _extraction_reports/zap_baseline_report.html _extraction_reports/19b_zap_baseline.html
```

## Pass criteria (Step-4 verification)

| Severity | Threshold |
|---|---|
| CRITICAL | 0 findings |
| HIGH | 0 findings |
| MEDIUM | Triaged with justification in this doc |
| LOW / INFO | acknowledged, no action required |

Any HIGH or CRITICAL finding blocks the promotion to GO.

## Summary

The 10 OWASP Top-10 controls are SHIPPED or SCAFFOLDED per
`docs/architecture/OWASP_COMPLIANCE.md`; no category is missing or
ignored. A full ZAP run is the remaining verification step once a live
stack is available.
