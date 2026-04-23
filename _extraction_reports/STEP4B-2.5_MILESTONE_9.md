# Milestone 9 — ML Page Section

## What was built
Full Kronos view on /ml page with:
- Per-symbol forecast table with sortable columns
- Horizon toggle (15m/1h/4h) with segmented control
- Symbol selector (NQ, MNQ, ES, MES)
- Accuracy metrics table (total, correct, accuracy %, last evaluated)
- Manual "Run Forecast" button triggering POST to /api/ml/kronos/forecast
- Color-coded accuracy thresholds (green ≥60%, neutral ≥45%, red <45%)

## Files changed
- `app/ui/src/app/(dashboard)/ml/page.tsx` (complete rewrite from scaffold)

## Test delta
- No new tests (frontend — TypeScript clean confirmed)

## Bugs found
None.
