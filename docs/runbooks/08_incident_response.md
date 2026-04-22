# 08 — Incident response

Order of operations when something goes wrong in production. Follow it even when your instincts say "just restart everything."

## 0. Triage

1. **What's broken?** UI loading? Orders executing wrong? P&L wrong? Broker disconnected?
2. **Is the TopStep account at risk?** If yes, **trip the kill-switch first** (see §1) before investigating.
3. **Is data actually wrong?** Check `/health/deep` and the audit log tail.

## 1. Kill-switch (stop the bleeding)

From a logged-in admin session:

```
POST /risk/kill-switch/trip
Content-Type: application/json
Authorization: Bearer <admin access token>

{ "reason": "one-line ops note", "context": { "detail": "what you saw" } }
```

From the UI: red **Kill Switch** button (top-right of dashboard).

This cancels every working order, flattens every position, and latches the switch. No new order can be placed until it is reset with admin MFA.

## 2. Diagnose

```bash
docker compose logs api --tail=200
docker compose logs ui  --tail=100

# Audit trail (JSONL, one record per line):
docker compose exec api sh -c "tail -n 200 logs/audit.jsonl"
```

Key signals:

* `risk_veto` rows in bursts → a rule is tripping; verify data quality.
* `order_filled` with unexpected prices → stale feed or slippage.
* `kill_switch_tripped` rows → check the `reason` field.

## 3. Mitigate

* **Data feed bad** → flip the feed to backup (Yahoo → Tradovate → manual replay).
* **Broker unreachable** → switch to paper mode; do not queue.
* **Auth service down** → kill the api pod, let docker restart. JWT remains valid up to 15 min.

## 4. Recover

1. Root-cause analysis before re-enabling.
2. Reset the kill-switch **only** from a logged-in admin account with valid MFA:
   ```
   POST /risk/kill-switch/reset
   { "authoriser": "bill@oneillcontractors.com", "mfa_token": "<6-digit TOTP>" }
   ```
3. Monitor for 30 min on paper before allowing live orders.

## 5. Postmortem

Every incident gets a postmortem doc in `docs/runbooks/incidents/<date>_<summary>.md`.
Required sections: timeline, root cause, blast radius, what worked, what didn't, action items with owners + ETAs.
