# 02 — Top-10 Elite Features of TopStepTrader

**Source repo:** `MrPike1426/TopStepTrader` (VB.NET / .NET 10 / WPF)
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21
**Mandatory context:** Source licence is *"Proprietary. All rights reserved."* — **no files copied in Phase 4**. The elite designs below are documented as **architectural patterns** so Step 2 can clean-room reimplement them in Python under a clear IP posture.

---

## Ranking criteria

For each candidate, a weighted score across:

- **TopStep-compliance fit** (Trailing Drawdown, MLL, consistency, end-of-day flat)
- **Execution quality** (synthetic OCO, tick-snap, min-stop)
- **Robustness under failure** (stale-bar guard, token refresh, cache staleness)
- **Transferable design** (how well the pattern survives a VB→Python port)
- **Novelty** (non-obvious, not found in Jesse/Backtrader/Freqtrade by default)

---

## The Top 10

### 1. API-Driven Min-Stop Enforcement with Local Fallback
**Source file:** `src/TopStepTrader.Services/Trading/TopStepXInstrumentCatalog.vb` (384 LOC)
**Elite because:** TopStepX rejects stop orders closer than a broker-enforced per-symbol minimum, which is *not* published statically. This module calls the ProjectX contract endpoint for authoritative mins, caches them for **15 min TTL**, and falls back to per-symbol defaults in `FavouriteContracts.vb` when the API is unreachable. The `ClampStopTicksAsync` helper snaps any caller-requested stop distance up to the binding minimum, preventing a whole category of runtime rejections.
**Dependencies:** ProjectX REST client, `IContractMetadataService`, `FavouriteContracts`.
**Adaptation notes:** Port as `risk/topstep_rules/min_stop_clamp.py`. Python equivalent uses `httpx.AsyncClient` + `functools.lru_cache(maxsize=..., ttl=900s)` (or `cachetools.TTLCache`). The *pattern* is what matters — the VB implementation is a mechanical rewrite.

### 2. Synthetic OCO via Pre-Flatten Bracket Cancellation
**Source file:** `src/TopStepTrader.Services/Trading/ProjectXOrderService.vb` (597 LOC) — `FlattenContractAsync`
**Elite because:** TopStepX/ProjectX lacks true OCO — if a bracket SL is resting and you send a flatten market order, the SL can fire *between* your cancel and the flatten, producing a double-trigger and a ghost reversal. This implementation (a) enumerates resting stop orders (type=4) on the contract, (b) cancels them first, (c) then sends the flatten. It also encodes the unusual *bracket tick sign convention* (long SL ticks negative, short SL ticks positive) which new integrators hit often.
**Dependencies:** PXOrderClient, `OrderType.Stop` (type=4), symbol tick math.
**Adaptation notes:** Port as `execution/topstepx/synthetic_oco.py`. Pattern generalises to Tradovate (which *does* have true brackets — noop passthrough) and NinjaTrader (which needs OCO group membership). Keep the cancel-before-flatten invariant as a reusable decorator.

### 3. Stale-Bar Market-Closed Guard with 3× Timeframe Rule
**Source file:** `src/TopStepTrader.Services/Trading/StrategyExecutionEngine.vb` (2,582 LOC) — stale-bar section (see CLAUDE.md for rationale)
**Elite because:** Bar-based engines wrongly trigger entries at the bell when the last bar is actually the previous day's close. This engine declares a bar *stale* when `barAgeMins > TimeframeMinutes × 3` (e.g. 15 min for 5-min bars). The 3× factor is justified by: (a) bar timestamp = *start* of period, (b) Yahoo 1–5 min propagation lag, (c) 30-sec engine poll jitter. On the fresh→stale transition the engine fires exactly one `ConfidenceUpdated` event with `IsMarketClosed=True`, suppresses entries, but keeps position management alive. Rock-solid design for non-24h instruments (equity indices, crude).
**Dependencies:** `IBarCollectionService`, engine state machine.
**Adaptation notes:** Port as `strategies/topstep_native/stale_bar_guard.py`. Expose the 3× multiplier as a config knob per symbol (crypto/24-7 instruments can be 10× or disabled).

### 4. Tick-Extension Take-Profit ("Extend-TP-on-Close")
**Source file:** `StrategyExecutionEngine.vb` — `ExtendTpIfClosedBeyondTargetAsync`
**Elite because:** When a bar *closes beyond* the current TP (momentum trade proving right), the engine advances the TP by `TpMultipleOfN × currentATR` (tick-snapped) and calls `EditPositionSlTpAsync` to push the new target broker-side. Cap = **3 advances** per trade; counter resets in `ResetTrailState`. Independent from the trailing SL ratchet. Materially outperforms a static TP on breakout bars without the "turn a win into a loss" risk of fully-discretionary extensions because it is step-gated.
**Dependencies:** `IOrderService.EditPositionSlTpAsync`, `TickMath`, ATR feed.
**Adaptation notes:** Port as `strategies/topstep_native/extend_tp_on_close.py`. Make the `3` advance cap + ATR multiplier configurable per persona.

### 5. Multi-Persona Risk Profile with SQLite-Persisted Overrides
**Source files:** `Core/Trading/RiskProfile.vb` (154 LOC) + `Services/Personas/PersonaService.vb` (170 LOC) + `Data/Entities/PersonaSettingsEntity.vb`
**Elite because:** Three built-in personas (**Lewis** / **Damian** / **Joe**) encoded as hardcoded fallbacks. `PersonaService` is a singleton that loads from SQLite on startup, falls back to `appsettings.json "Personas"`, and exposes live-mutable values. All VMs call `_personaService.GetProfile(name)` — **never** the hardcoded class directly. "Reset to defaults" deletes the SQLite row. Clean layering: immutable defaults → config override → persisted user override → in-memory cache. This is the correct design for "editable strategy knobs that must survive restarts but never silently corrupt."
**Dependencies:** EF Core, `IOptions<PersonasSettings>`, SQLite.
**Adaptation notes:** Port as `risk/topstep_rules/persona_profiles.py` + `risk/position_sizing/persona_service.py`. Use SQLAlchemy + Pydantic for the same layering. The persona values map directly to `config/accounts/<persona>.yaml` under the mission's canonical structure.

### 6. Multi-Instrument × Multi-Timeframe Backtest ("Maximum Effort" 1,728-run sweep)
**Source file:** `Services/Backtest/BacktestEngine.vb` (1,584 LOC) + `BacktestViewModel.ExecuteMaximumEffort`
**Elite because:** A single button runs **3 personas × 12 instruments × 6 strategies × 8 timeframes = 1,728 backtests**, sorted-live into a DataGrid by P&L descending, with the top-20 sent to Claude Haiku for *quantitative analysis* (overfitting warnings, live-trade recommendation). ATR-mode SL/TP is always on in MaxEffort so cross-instrument comparison is apples-to-apples. Yahoo per-timeframe limits (7d/60d/730d) are enforced per run.
**Dependencies:** `BarCollectionService` (Yahoo cache), `ClaudeReviewService`, `IPersonaService`.
**Adaptation notes:** Port as `backtesting/sweep_runner.py`. Use `ProcessPoolExecutor` for parallelism (VB version is sequential — Python wins here). Claude Haiku call pattern is directly reusable.

### 7. Yahoo Finance Cache with 24-Hour Staleness Check & Non-Native Timeframe Synthesis
**Source file:** `Services/Market/BarCollectionService.vb` (420 LOC)
**Elite because:** Hybrid cache — returns cached bars only if **(a) ≥ 50 bars exist, (b) span ≥ 80 % of request, AND (c) latest bar is < 24 h old**. Weekly reruns accumulate fresh bars via `INSERT OR IGNORE`. Translates instrument IDs (e.g. `GOLD.24-7`) to Yahoo tickers (`GC=F`) via `FavouriteContracts.YahooSymbol` so storage keys are roll-stable (never GC-MayK26). Synthesises non-native timeframes (`TenMinute` from 5-min; `TwoHour`/`FourHour` from 1-hr) and stores them under their own `BarTimeframe` discriminator so they accumulate independently.
**Dependencies:** `YahooFinanceHistoryClient`, `BarRepository`, `FavouriteContracts`.
**Adaptation notes:** Port as `data/feeds/yahoo_bar_cache.py`. Swap SQLite for DuckDB or Parquet-backed cache if HFT-adjacent. The 3-check cache-hit rule is the pattern to preserve.

### 8. Proactive JWT Refresh via Hosted Worker (TokenRefreshWorker)
**Source file:** `Services/Background/TokenRefreshWorker.vb` (85 LOC)
**Elite because:** `IHostedService` that proactively refreshes the ProjectX JWT *before* expiry (vs the usual lazy-refresh-on-401 pattern, which loses in-flight orders). Paired with `BarIngestionWorker` (113 LOC) that polls market data at config intervals and persists to SQLite. Both run for the app lifetime; both survive transient network errors via Polly retry policies (declared in `ApiServiceExtensions.vb`).
**Dependencies:** `Microsoft.Extensions.Hosting`, `Polly`, `IAuthService`.
**Adaptation notes:** Port as `execution/topstepx/token_refresh.py` + `app/core/background/bar_ingestion.py`. Use `asyncio.create_task` + an `apscheduler` cron, or FastAPI's `BackgroundTasks`. The "refresh before 401" pattern is the value.

### 9. Claude Haiku-Backed Strategy & Backtest Analysis
**Source file:** `Services/AI/ClaudeReviewService.vb` (548 LOC)
**Elite because:** Three surgically-scoped methods — `ReviewStrategyAsync` (strategy improvements), `ConfidenceCheckAsync` (macro/session bias per contract), `AnalyseBacktestResultsAsync` (top-20 backtest grid → prose verdict). The backtest analyser **always forces `claude-haiku-4-5-20251001`** regardless of user config, for cost efficiency — the prompt is deterministic and short, so Haiku is the right tier. Keys come from `ApiKeyStore` with `appsettings.json` fallback. Registered **Scoped** (not Singleton) so each VM gets a fresh instance.
**Dependencies:** `ApiKeyStore`, Anthropic HTTP client (inline or via `anthropic` SDK equivalent).
**Adaptation notes:** Port as `ml/inference/claude_review.py`. Use the official `anthropic` Python SDK. Add **prompt caching** (cache the system prompt + persona definitions — they are stable) per Anthropic best practice; the VB version does not and is leaving money on the table.

### 10. TopStep Instrument Catalog (Decimal-Precise Tick Math + Contract Roll Metadata)
**Source files:** `Core/Trading/FavouriteContracts.vb` (254 LOC) + `Core/Trading/TickMath.vb` (85 LOC)
**Elite because:** Master instrument table covering CME Micros — **MES** (S&P, tick 0.25, $1.25), **MNQ** (Nasdaq, tick 0.25, $0.50), **MGC** (Gold, tick 0.10, $1), **MCLE** (Crude, tick 0.01, $1), **MYM** (Dow), **MBT** (Bitcoin), **M6E** (EUR/USD) — each with: ProjectX contract ID (roll-aware, e.g. `CON.F.US.MGC.Q26` = Aug-2026 front), tick size, tick value, per-symbol `PxMinStopDollars`, `CommissionTickBuffer`, Yahoo symbol for backtest data. `TickMath` uses `Decimal` (not `Double`) to avoid FP rounding at small tick sizes. `TicksBetween` uses round-half-away-from-zero so partial ticks never silently vanish.
**Dependencies:** None (pure module).
**Adaptation notes:** Port as `config/symbols/topstep_micros.yaml` (data) + `execution/topstepx/tick_math.py` (helpers, using `decimal.Decimal`). The YAML/JSON data table is the single source of truth the mission's structure calls for under `config/symbols/`. **Roll months need refresh** (Q26 → Z26 etc. on calendar rotation) — document the upstream responsibility.

---

## Mission-Category Coverage Matrix

| Mission category (priority order) | Covered by | Feature # |
|---|---|---|
| Trailing Drawdown tracking | Partially — engine tracks P&L, does **not** ship a formal TDD ledger. TODO for Step 2. | — (gap) |
| Max Loss Limit (MLL) guard | `RiskSettings.DailyLossLimit` + engine halt path. **Not a true combine-rule MLL** (which is account-lifetime, not daily). TODO for Step 2. | #5 (partial) |
| Consistency rule enforcement | **Missing.** TODO for Step 2. | — (gap) |
| Position sizing by account phase | Persona system is orthogonal — does **not** key on Combine/PA/Funded. TODO for Step 2. | #5 (partial) |
| Order routing (Tradovate / NT / Rithmic) | Mismatch — ships **ProjectX/TopStepX only**. | #2 (pattern) |
| Real-time P&L monitoring | `ProjectXOrderService.GetLatestPriceAsync` — bar-based P&L (not tick-based). | #2 (partial) |
| End-of-day flat enforcement | **Missing as a formal rule.** TODO for Step 2. | — (gap) |
| News blackout windows | **Missing.** TODO for Step 2. | — (gap) |
| Symbol-specific tick/point logic | **Fully covered.** | **#10** |
| Kill-switch / circuit breaker | `RiskHaltReason` enum + engine halt; no unified kill-switch component. | — (partial) |

### Gaps to fill in Step 2 (TopStep-native, not inherited)
1. **Trailing Drawdown ledger** — a service that computes `balance - max(balance_watermark - TDD_amount)` per TopStep spec, per account phase.
2. **Consistency rule checker** — enforces ≤ 50 % of total profit on any single day (TopStep combine rule).
3. **Phase-aware position sizer** — Combine (max 1 MES), PA (max 3 MES scaled), Funded (full sizing).
4. **News blackout service** — blocks entries ± N min around CPI/FOMC/NFP (use a calendar feed).
5. **Kill-switch** — single `IKillSwitch.Trip(reason)` that (a) cancels resting orders, (b) flattens positions, (c) latches the engine off until operator reset.
6. **End-of-day flat worker** — scheduled flat-all at 16:58 ET for equity-index and at instrument-specific cutoffs for others.

---

## License Reminder

Because of the proprietary license on the source, **none of the files above were copied in Phase 4**. The designs are documented at a level that supports clean-room reimplementation in Python for Step 2; implementations should cite this report (`02_TopStepTrader_elite_features.md`) as the design reference, not the VB source.
