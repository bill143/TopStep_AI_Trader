# Milestone 8 — Dashboard Widget

## What was built
`KronosForecastCard` component showing current NQ 15m/1h/4h direction probabilities on the /dashboard page. Features:
- Three-column grid layout (one per horizon)
- Color-coded direction indicators (green/red/neutral)
- Probability, confidence, and predicted range display
- Placeholder/loading state with pulse animation
- Uses TanStack Query with 30s refetch interval

## Files changed
- `app/ui/src/components/ml/KronosForecastCard.tsx` (new)
- `app/ui/src/app/(dashboard)/dashboard/page.tsx` (added import + card placement)

## Test delta
- No new tests (frontend component — TypeScript clean confirmed)

## Bugs found
None.
