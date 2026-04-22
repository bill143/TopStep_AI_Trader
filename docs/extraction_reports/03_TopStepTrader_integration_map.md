# 03 — Integration Map (Phase 4)

**Status: NO SOURCE FILES COPIED.**

The source repository (`MrPike1426/TopStepTrader`) is licenced *"Proprietary. All rights reserved."* Per the mission's own constraint — *"If a file's license is unclear or restrictive, flag it in the extraction report and DO NOT copy it"* — Phase 4 physical copying is halted.

This document instead records the **target-landing map** that Step 2 will execute once the licence posture is resolved (either by confirmed ownership/permission, or by clean-room Python reimplementation). Every row includes: original path → planned new path, planned adaptations, planned test coverage, new dependencies.

---

## Landing Map (for Step 2 — all rows currently **PENDING_LICENCE**)

| # | Feature | Original path (VB.NET) | Planned destination | Planned adaptations | Test home | New deps |
|---|---|---|---|---|---|---|
| 1 | Min-stop clamp w/ TTL cache | `src/TopStepTrader.Services/Trading/TopStepXInstrumentCatalog.vb` | `risk/topstep_rules/min_stop_clamp.py` | Reimplement in Python with `httpx.AsyncClient` + `cachetools.TTLCache(maxsize=64, ttl=900)`. Fallback table reads from `config/symbols/topstep_micros.yaml`. | `tests/risk/test_min_stop_clamp.py` | `httpx`, `cachetools` |
| 2 | Synthetic OCO (cancel-before-flatten) | `src/TopStepTrader.Services/Trading/ProjectXOrderService.vb` (`FlattenContractAsync`) | `execution/topstepx/synthetic_oco.py` + cross-broker decorator in `execution/_common/oco.py` | Keep cancel-before-flatten invariant; generalise for Tradovate (native OCO → passthrough) and NinjaTrader (OCO group). | `tests/execution/test_synthetic_oco.py` | broker-specific SDKs |
| 3 | Stale-bar market-closed guard (3× rule) | `src/TopStepTrader.Services/Trading/StrategyExecutionEngine.vb` (stale-bar section) | `strategies/topstep_native/stale_bar_guard.py` | Expose `stale_multiplier` per symbol in `config/symbols/`; default 3 for RTH-only, 10 or disabled for 24-7 (crypto, forex). | `tests/strategies/test_stale_bar_guard.py` | pure-python |
| 4 | Extend-TP-on-close | `StrategyExecutionEngine.vb` (`ExtendTpIfClosedBeyondTargetAsync`) | `strategies/topstep_native/extend_tp_on_close.py` | Configurable advance cap (default 3) and ATR multiplier via `config/accounts/<persona>.yaml`. Call into broker adapter's `edit_brackets()`. | `tests/strategies/test_extend_tp.py` | pure-python |
| 5 | Multi-persona risk profiles | `Core/Trading/RiskProfile.vb` + `Services/Personas/PersonaService.vb` + `Data/Entities/PersonaSettingsEntity.vb` | `risk/topstep_rules/persona_profiles.py` + `risk/position_sizing/persona_service.py` + `config/accounts/{lewis,damian,joe}.yaml` | Three-tier layering: Pydantic defaults → YAML override → SQLite persisted override → in-memory cache. | `tests/risk/test_persona_service.py` | `pydantic`, `sqlalchemy` (or `sqlmodel`) |
| 6 | Maximum-Effort backtest sweep (1,728-run) | `Services/Backtest/BacktestEngine.vb` + `BacktestViewModel.ExecuteMaximumEffort` | `backtesting/sweep_runner.py` | Parallelise with `ProcessPoolExecutor` (VB version is sequential). Results to Parquet; top-20 → Claude Haiku analyser. | `tests/backtesting/test_sweep_runner.py` | `pandas`, `pyarrow`, `anthropic` |
| 7 | Yahoo bar cache w/ 24-h staleness + non-native TF synthesis | `Services/Market/BarCollectionService.vb` | `data/feeds/yahoo_bar_cache.py` + `data/cache/bars.duckdb` | Swap SQLite for DuckDB (Parquet-native). Preserve 3-check cache-hit rule (50 bars ∧ ≥80 % span ∧ <24 h). | `tests/data/test_yahoo_cache.py` | `yfinance`, `duckdb`, `pandas` |
| 8 | Proactive JWT refresh worker | `Services/Background/TokenRefreshWorker.vb` (85 LOC) + `BarIngestionWorker.vb` (113 LOC) | `execution/topstepx/token_refresh.py` + `app/core/background/bar_ingestion.py` | `asyncio.create_task` + `apscheduler.AsyncIOScheduler`. Polly retry → `tenacity` decorator. | `tests/execution/test_token_refresh.py` | `tenacity`, `apscheduler` |
| 9 | Claude Haiku strategy/backtest reviewer | `Services/AI/ClaudeReviewService.vb` (548 LOC) | `ml/inference/claude_review.py` | Use official `anthropic` Python SDK. Add **prompt caching** on the system prompt + persona definitions (stable content). Force `claude-haiku-4-5-20251001` for backtest analysis per original design. | `tests/ml/test_claude_review.py` | `anthropic` |
| 10 | TopStep instrument catalog + decimal tick math | `Core/Trading/FavouriteContracts.vb` + `Core/Trading/TickMath.vb` | `config/symbols/topstep_micros.yaml` (data) + `execution/topstepx/tick_math.py` (helpers) | Data table to YAML; helpers use `decimal.Decimal`. Document quarterly roll-month rotation as an upstream responsibility (Q26 → Z26 etc.). | `tests/execution/test_tick_math.py` | `pyyaml`, stdlib `decimal` |

---

## Gap-Fill Tasks (Net-New in Step 2 — No Direct Extraction Equivalent)

These are TopStep-compliance features the source repo does **not** cover. They are the core deliverables of Step 2 and do **not** hit any licence issue.

| # | New component | Destination | Notes |
|---|---|---|---|
| G1 | Trailing Drawdown (TDD) ledger | `risk/topstep_rules/trailing_drawdown.py` | Compute `balance - max(watermark - TDD_amount, starting_balance - TDD_amount)` per TopStep rules. Phase-aware. |
| G2 | Max Loss Limit (MLL) guard | `risk/topstep_rules/max_loss_limit.py` | Lifetime rule, not daily — distinct from `DailyLossLimit` in source. |
| G3 | Consistency rule checker | `risk/topstep_rules/consistency_rule.py` | ≤ 50 % of total profit on any single day. |
| G4 | Phase-aware position sizer | `risk/position_sizing/phase_aware_sizer.py` | Combine (capped), PA (scaled), Funded (full). |
| G5 | News blackout service | `risk/topstep_rules/news_blackout.py` | Blocks entries ± N min around CPI / FOMC / NFP. Uses `config/schedules/news_calendar.yaml`. |
| G6 | Kill-switch | `risk/kill_switch/kill_switch.py` | Single `Trip(reason)` → cancel all → flatten all → latch off. |
| G7 | End-of-day flat worker | `live/eod_flatten.py` | Scheduled flat-all at symbol-specific cutoffs (16:58 ET for equity indices; later for CL/GC). |

---

## Copy Ledger

| Files copied | 0 |
| --- | --- |
| Licence files recognised | 1 (README §License — restrictive) |
| Files flagged as blocked | All 178 `*.vb` files |
| Test status | N/A — nothing to test |

---

## Required Header for Any Future Copy

If the licence blocker is resolved (ownership confirmed / explicit permission / relicence) and direct copying becomes permissible, every extracted file must include the following header, per mission spec:

```python
# SOURCE: TopStepTrader (https://github.com/MrPike1426/TopStepTrader.git)
# ORIGINAL PATH: <original path>
# EXTRACTED: <ISO-8601 timestamp>
# ADAPTATIONS: <one-line summary>
```

For the more-likely path — **clean-room Python reimplementation** — the header should read:

```python
# DESIGN REFERENCE: _extraction_reports/02_TopStepTrader_elite_features.md §<feature-number>
# REIMPLEMENTED: <ISO-8601 timestamp>
# NOTES: <adaptation highlights>
```

This distinguishes ports from inspired reimplementations and keeps the IP posture clean.
