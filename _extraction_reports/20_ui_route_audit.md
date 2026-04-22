# UI Route Audit — 2026-04-21

## Link Targets Found

| Source File | Line | Target Route |
|---|---|---|
| `(auth)/login/page.tsx` | 100 | `/register` |
| `(dashboard)/layout.tsx` | 5 | `/dashboard` |
| `(dashboard)/layout.tsx` | 6 | `/agents` |
| `(dashboard)/layout.tsx` | 7 | `/strategies` |
| `(dashboard)/layout.tsx` | 8 | `/backtest` |
| `(dashboard)/layout.tsx` | 9 | `/risk` |
| `(dashboard)/layout.tsx` | 10 | `/execution` |
| `(dashboard)/layout.tsx` | 11 | `/ml` |
| `(dashboard)/layout.tsx` | 12 | `/settings` |
| `(dashboard)/layout.tsx` | 13 | `/admin` |

## Existing Pages

| Route | File |
|---|---|
| `/` | `app/page.tsx` (redirects to `/dashboard`) |
| `/login` | `(auth)/login/page.tsx` |
| `/dashboard` | `(dashboard)/dashboard/page.tsx` |

## Dangling Routes (linked but no page.tsx)

1. `/register` — from login page
2. `/agents` — from dashboard sidebar
3. `/strategies` — from dashboard sidebar
4. `/backtest` — from dashboard sidebar
5. `/risk` — from dashboard sidebar
6. `/execution` — from dashboard sidebar
7. `/ml` — from dashboard sidebar
8. `/settings` — from dashboard sidebar
9. `/admin` — from dashboard sidebar
10. `/mfa` — anticipated auth route (scaffolded proactively)
