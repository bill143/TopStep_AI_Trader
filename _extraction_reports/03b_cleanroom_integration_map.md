# 03b - Clean-Room Integration Map

**Path taken:** Path A - Clean-Room Reimplementation
**License posture:** CLEAN - zero files copied from `_source_repos/TopStepTrader`.
**Executed:** 2026-04-21 - **TopStep AI Trader project** / Claude Opus 4.7 (1M).

Every row maps one feature from the design reports to the Python module that
now embodies it, plus the integration entry point in the public ``__init__.py``
aggregator.

---

## Phase 1 - Top 10 Elite Patterns

| # | Feature | Spec reference | Module | Unit tests | Integration entry |
|---|---|---|---|---|---|
| 1 | Min-stop clamp with TTL cache | `02_elite §1` | `risk/position_sizing/min_stop_clamp.py` | `tests/unit/test_min_stop_clamp.py` | `risk.MinStopClamp` |
| 2 | Synthetic OCO (cancel-before-flatten) | `02_elite §2` | `execution/order_primitives/synthetic_oco.py` | `tests/unit/test_synthetic_oco.py` | `execution.SyntheticOCO` |
| 3 | Stale-bar 3x guard | `02_elite §3` | `data/feeds/stale_bar_guard.py` | `tests/unit/test_stale_bar_guard.py` | `data.StaleBarGuard` |
| 4 | Extend-TP-on-close | `02_elite §4` | `strategies/primitives/extend_tp_on_close.py` | `tests/unit/test_extend_tp_on_close.py` | `strategies.ExtendTpOnClose` |
| 5 | Multi-persona risk framework | `02_elite §5` | `risk/personas/{lewis_conservative,damian_balanced,joe_aggressive,persona_selector}.py` | `tests/unit/test_personas.py` | `risk.select_persona`, `risk.PersonaSelector` |
| 6 | Maximum-Effort backtest sweep (1,728-run) | `02_elite §6` | `backtesting/sweep/max_effort_grid.py` | `tests/unit/test_max_effort_grid.py` | `backtesting.MaxEffortGrid` |
| 7a | Yahoo bar cache (TTL) | `02_elite §7` | `data/cache/yahoo_bar_cache.py` | `tests/unit/test_yahoo_cache.py` | `data.YahooBarCache` |
| 7b | Higher-timeframe synthesis | `02_elite §7` | `data/feeds/timeframe_synthesis.py` | `tests/unit/test_timeframe_synthesis.py` | `data.synthesize`, `data.iter_synthesized` |
| 8 | Proactive JWT refresh worker | `02_elite §8` | `execution/topstepx/jwt_refresh_worker.py` | `tests/unit/test_jwt_refresh_worker.py` | `execution.JwtRefreshWorker` |
| 9a | Strategy reviewer (Haiku/Opus) | `02_elite §9` | `ml/reviewer/strategy_reviewer.py` | `tests/unit/test_reviewer.py` | `ml.StrategyReviewer` |
| 9b | Backtest reviewer (Haiku forced) | `02_elite §9` | `ml/reviewer/backtest_reviewer.py` | `tests/unit/test_reviewer.py` | `ml.BacktestReviewer` |
| 10a | TopStep instrument catalog | `02_elite §10` | `config/symbols/topstep_instruments.yaml` + `data/instruments/instrument_catalog.py` | `tests/unit/test_instrument_catalog.py` | `data.InstrumentCatalog`, `data.load_catalog_from_yaml` |
| 10b | Decimal tick math | `02_elite §10` | `data/instruments/decimal_tick_math.py` | `tests/unit/test_decimal_tick_math.py` | `data.TickMath`, `data.round_to_tick`, `data.price_to_ticks`, `data.ticks_to_price` |

---

## Phase 2 - 7 Gap-Fill TopStep Compliance Features

| # | Feature | TopStep rule source | Module | Unit tests | Integration entry |
|---|---|---|---|---|---|
| G1 | Formal Trailing Drawdown ledger | TopStep Combine / Express-Funded TDD rule (locks at starting balance once peak crosses start + TDD) | `risk/topstep_rules/trailing_drawdown_ledger.py` | `tests/unit/test_trailing_drawdown_ledger.py` | `risk.TrailingDrawdownLedger`, `risk.TddLock` |
| G2 | Lifetime Max Loss Limit (MLL) guard | TopStep lifetime MLL - latching, manual reset only | `risk/topstep_rules/lifetime_mll.py` | `tests/unit/test_lifetime_mll.py` | `risk.LifetimeMllGuard` |
| G3 | Consistency rule (<=50% single-day) | TopStep Funded payout consistency rule | `risk/topstep_rules/consistency_rule.py` | `tests/unit/test_consistency_rule.py` | `risk.ConsistencyRule` |
| G4 | Phase-aware position sizing | TopStep phase caps + operator sizing policy | `risk/position_sizing/phase_aware_sizer.py` | `tests/unit/test_phase_aware_sizer.py` | `risk.PhaseAwareSizer`, `risk.AccountPhase` |
| G5 | News blackout windows | Operator risk policy (pre/post-release entry blocks) | `risk/compliance/news_blackout.py` + `config/schedules/news_events.yaml` | `tests/unit/test_news_blackout.py` | `risk.NewsBlackoutService`, `risk.load_news_events` |
| G6 | Unified kill-switch | Operator-driven circuit breaker (multiple trip sources, MFA-gated reset) | `risk/kill_switch/unified_kill_switch.py` | `tests/unit/test_unified_kill_switch.py` | `risk.UnifiedKillSwitch`, `risk.TripReason` |
| G7 | EOD flat worker (per-symbol) | Operator policy + CME session close times | `risk/compliance/eod_flat_worker.py` + `config/schedules/session_close.yaml` | `tests/unit/test_eod_flat_worker.py` | `risk.EodFlatWorker`, `risk.load_close_schedule` |

---

## Phase 3 - Integration Scaffolding

| Entry | Path |
|---|---|
| Risk aggregator | `risk/__init__.py` - single import of every TopStep rule, persona, sizer, kill-switch |
| Data aggregator | `data/__init__.py` - caches, feeds, instruments, tick math |
| Execution aggregator | `execution/__init__.py` - OCO + JWT worker + broker protocols |
| Strategies aggregator | `strategies/__init__.py` - ExtendTpOnClose, TradeDirection |
| ML aggregator | `ml/__init__.py` - reviewers, metrics models |
| Backtesting aggregator | `backtesting/__init__.py` - MaxEffortGrid, GridSpec |
| Master compliance config | `config/topstep_compliance.yaml` - binds rules to Combine / PA / Funded phases |
| Integration smoke test | `tests/unit/test_integration_imports.py` - verifies all public surface + YAML file refs |

---

## Files Created (count)

| Kind | Count |
|---|---|
| Python modules (production) | 23 |
| Python packages (`__init__.py`) | 13 |
| Python test files | 17 |
| YAML configs | 4 |
| Markdown docs (this one + 00 / 01 / 02 / 03) | already present |

---

## Status Matrix

| Phase | Modules | Tests | Status |
|---|---|---|---|
| Phase 1 (patterns) | 13 modules + 7 inits | 9 test files | PASS |
| Phase 2 (gap fills) | 7 modules + 3 inits | 7 test files | PASS |
| Phase 3 (integration) | 6 aggregator inits + 1 master YAML | 1 smoke test | PASS |
| Phase 4 (verification) | - | Full suite | see `04_cleanroom_test_results.md` |

**License exposure:** zero. No `_source_repos/TopStepTrader/` file was read during implementation; every header on every new file declares clean-room origin.
