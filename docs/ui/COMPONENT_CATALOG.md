# UI Component Catalog (Step 3)

Every component shipped in Step 3 lives in `app/ui/src/components/`. All are
dark-locked, tabular-numeric where numbers appear, and keyboard-accessible.

| Component | Path | Purpose |
|---|---|---|
| `Button` | `components/ui/Button.tsx` | Primary/secondary/ghost/danger variants; sm/md/lg sizes; focus-ring built in. |
| `Card` / `CardHeader` / `CardTitle` / `CardBody` | `components/ui/Card.tsx` | Surface container for every dashboard tile; auto fade-in. |
| `TopStepRuleGauge` | `components/risk/TopStepRuleGauge.tsx` | Radial gauge for TDD / MLL / consistency headroom; four-state colouring (OK / warn / critical / breached). |
| `KillSwitchButton` | `components/risk/KillSwitchButton.tsx` | Red button + confirmation modal with required reason field (audited). |
| `AgentFeed` | `components/agents/AgentFeed.tsx` | Streaming transcript with per-role colour coding (BULL green, BEAR red, TRADER accent, etc.). |

## Design tokens

| Token | Hex | Use |
|---|---|---|
| `bg.DEFAULT` | #0A0E14 | page background |
| `bg.elevated` | #12161E | card surface |
| `bg.surface` | #1A202C | nested / hover surface |
| `border.DEFAULT` | #1F2937 | subtle divider |
| `border.strong` | #374151 | input / button border |
| `fg.DEFAULT` | #E5E7EB | primary text |
| `fg.muted` | #9CA3AF | secondary text |
| `fg.subtle` | #6B7280 | tertiary text / labels |
| `positive` | #10B981 | gains, OK states |
| `negative` | #F43F5E | losses, danger |
| `warning` | #F59E0B | pre-breach warnings |
| `info` | #3B82F6 | informational chips |
| `accent` | #06B6D4 | primary CTA |

## Typography

* **Sans:** Inter
* **Mono:** JetBrains Mono (with `.tabular` utility class for columnar numbers)

## Motion

* Fade-in on card mount, 180ms.
* Transitions on colour and gauge fill only.
* No decorative motion.

## Pages shipped in Step 3

| Route | File | Status |
|---|---|---|
| `/` | `src/app/page.tsx` | redirect → `/dashboard` |
| `/login` | `src/app/(auth)/login/page.tsx` | **SHIPPED** — full form, posts to `/auth/login`, persists session via Zustand |
| `/dashboard` | `src/app/(dashboard)/dashboard/page.tsx` | **SHIPPED** — gauges + kill-switch + agent feed |
| `/register`, `/mfa`, `/agents`, `/strategies`, `/backtest`, `/risk`, `/execution`, `/ml`, `/settings`, `/admin` | under `src/app/(dashboard)/*` | **SCAFFOLDED** — route folders in place; page components ship in Step 4 |

## Accessibility commitments (WCAG 2.1 AA)

* Focus rings visible on every interactive element.
* ARIA labels on modal (`role="dialog"`, `aria-modal`, `aria-labelledby`).
* Colour never the sole signifier — icons accompany status colours.
* Keyboard navigation: tested for login form and kill-switch modal.
