# 01 — TopStepTrader Repository Inventory

**Source:** https://github.com/MrPike1426/TopStepTrader.git
**Cloned to:** `C:\TradingAgents-main\TopStep AI Trader\_source_repos\TopStepTrader`
**Extraction date:** 2026-04-21
**Analyst:** Claude Opus 4.7 (1M) for operator Bill Asmar

---

## 1. Provenance & License

| Field | Value |
|---|---|
| Git remote | `https://github.com/MrPike1426/TopStepTrader.git` |
| Author | `MrPike1426 <misterpike@gmail.com>` |
| Commits | 2 (initial + onboarding docs) |
| `LICENSE` file | **ABSENT** — no SPDX identifier in repo |
| `README.md` §License (line 466–468) | **"Proprietary. All rights reserved."** |

**BLOCKING FINDING:** The repository's only licence declaration is restrictive. Per this mission's Phase 5 constraint (*"License compatibility confirmed (must be MIT, Apache-2.0, BSD, or similar permissive)"*) and Phase-constraint rule (*"If a file's license is unclear or restrictive, flag it in the extraction report and DO NOT copy it"*), no source files may be copied until ownership/permission is clarified.

See §8 of this document and `00_STEP1_COMPLETE.md` for the resolution path.

---

## 2. Directory Tree (3 levels deep)

```
TopStepTrader/
├── .gitattributes
├── .gitignore
├── ADAPTIVE_ENGINE_PLAN.md        (43 KB — roadmap)
├── AI_AUGMENTATION_PLAN.md        (30 KB — AI roadmap)
├── CLAUDE.md                      (22 KB — AI assistant guide)
├── HLD.md                         (16 KB — High-Level Design)
├── LLD.md                         (42 KB — Low-Level Design)
├── README.md                      (22 KB — user/dev README)
├── TICKET_AI_AUGMENTATION.md      (53 KB — ticket/spec)
├── TODO.md                        (4 KB)
├── TopStepTrader.slnx             (solution — VS2022+ XML format)
├── build7.ps1                     (PowerShell build helper)
├── Day Trading Strategies/        (26 PDFs/ePubs/DOCX — third-party educational reference)
│   ├── Claude Project Files/
│   └── New folder/
├── Screenshots/                   (9 PNGs, 4 CSVs — non-code assets)
├── eToro_API_Docs/                (17 TXT files — external API reference only, no code)
└── src/
    ├── TopStepTrader.API/         (broker HTTP + SignalR clients)
    │   ├── Adapters/              (BrokerModelAdapter.vb)
    │   ├── Http/
    │   │   ├── ProjectX/          (PXAccountClient, PXContractClient, PXHistoryClient,
    │   │   │                       PXHttpClientBase, PXOrderClient)
    │   │   └── YahooFinanceHistoryClient.vb
    │   ├── Hubs/                  (MarketHubClient, UserHubClient — SignalR)
    │   ├── Models/
    │   │   ├── Requests/          (LoginKeyRequest, ProjectXRequests)
    │   │   └── Responses/         (AuthResponse, BarResponse, ContractResponse,
    │   │                           ProjectXResponses)
    │   └── RateLimiting/          (RateLimiter.vb)
    ├── TopStepTrader.Core/        (domain, interfaces, enums, settings)
    │   ├── Enums/                 (BarTimeframe, BrokerType, OrderSide, OrderStatus,
    │   │                           OrderType, RiskHaltReason, SignalType,
    │   │                           StrategyConditionType, StrategyIndicatorType,
    │   │                           TrendConfidence, TrendDirection)
    │   ├── Events/                (PositionUpdateEventArgs, SignalGeneratedEventArgs)
    │   ├── Interfaces/            (IAccountService, IApiKeyStore, IAuthService,
    │   │                           IBacktestService, IBalanceHistoryService,
    │   │                           IBarCollectionService, IContractMetadataService,
    │   │                           IModelTrainingService, IOrderService, IPersonaService,
    │   │                           ITradingSessionContext)
    │   ├── Logging/               (DebugLog)
    │   ├── Models/                (Account, BacktestResult, BalanceHistory, Contract,
    │   │                           Diagnostics/, LivePositionSnapshot, MarketBar,
    │   │                           ModelMetrics, Order, PersonaProfile, PreTradeContext,
    │   │                           Quote, StrategyDefinition, TradeOutcome, TradeSignal,
    │   │                           TrendAnalysisResult, TrendSnapshotResult)
    │   ├── Settings/              (ApiKeySettings, ApiSettings, ClaudeSettings,
    │   │                           PersonasSettings, ProjectXSettings, RiskSettings,
    │   │                           TradingSettings)
    │   └── Trading/               (FavouriteContracts, RiskProfile, StrategyDefaults,
    │                               TickMath)
    ├── TopStepTrader.Data/        (EF Core + SQLite)
    │   ├── Entities/              (BacktestRunEntity, BalanceHistoryEntity, BarEntity,
    │   │                           ContractCacheEntity, OrderEntity,
    │   │                           PersonaSettingsEntity, RiskEventEntity, SignalEntity,
    │   │                           TradeOutcomeEntity)
    │   └── Repositories/          (BacktestRepository, BarRepository,
    │                               ContractCacheRepository, OrderRepository,
    │                               SignalRepository, TradeOutcomeRepository)
    ├── TopStepTrader.ML/
    │   ├── Features/              (BarFeatureExtractor, TechnicalIndicators — 864 LOC)
    │   ├── Models/                (BarFeatureVector, SignalPrediction)
    │   ├── Prediction/            (ModelManager, SignalPredictor)
    │   └── Training/              (SignalModelTrainer)
    ├── TopStepTrader.Services/
    │   ├── AI/                    (ClaudeReviewService — 548 LOC)
    │   ├── Auth/                  (empty in tree listing — verify)
    │   ├── Background/            (BarIngestionWorker, TokenRefreshWorker)
    │   ├── Backtest/              (BacktestEngine — 1,584 LOC; BacktestMetrics)
    │   ├── Diagnostics/           (empty in tree listing — verify)
    │   ├── Market/                (AccountService, BalanceHistoryService,
    │   │                           BarCollectionService, BarIngestionService,
    │   │                           IBarIngestionService, TopStepXBarIngestionService)
    │   ├── Personas/              (PersonaService)
    │   └── Trading/               (ContractMetadataService, CryptoStrategyExecutionEngine,
    │                               IPumpNDumpExecutionEngine, ISniperExecutionEngine,
    │                               LultDivergenceStrategy, MultiConfluenceStrategy,
    │                               NakedTraderAnalyser, ProjectXOrderService,
    │                               PumpNDumpExecutionEngine, SniperExecutionEngine,
    │                               StrategyExecutionEngine — 2,582 LOC,
    │                               StrategyParserService, TopStepXInstrumentCatalog,
    │                               TradingSessionContext, TrendAnalysisService)
    ├── TopStepTrader.Tests/
    │   ├── Backtest/              (BacktestMetricsTests, BarCollectionServiceTests,
    │   │                           StrategyDefaultsTests)
    │   ├── Data/                  (BarRepositoryTests)
    │   ├── Trading/               (AiTradingWorkflowTests, CryptoStrategyEngineTests,
    │   │                           NakedTraderTests, TopStepXTickTests,
    │   │                           TrailingBracketTests)
    │   └── ViewModels/            (SniperViewModelTests)
    └── TopStepTrader.UI/          (WPF MVVM desktop app)
        ├── Assets/                (app.ico)
        ├── Controls/              (custom WPF controls)
        ├── Infrastructure/        (AppBootstrapper — DI composition root)
        ├── Styles/                (XAML resource dictionaries)
        ├── ViewModels/            (17 VMs incl. Hydra, AssetBassett, Backtest, Persona)
        └── Views/                 (14 views, each with .xaml + .xaml.vb codebehind)
```

---

## 3. Language & LOC Breakdown

| Language | Files | LOC |
|---|---:|---:|
| VB.NET (`*.vb`) | 178 | **37,549** |
| XAML (`*.xaml`) | 23 | **8,257** |
| Markdown (`*.md`) | 8 | ~230 KB (docs/specs) |
| VB Project (`*.vbproj`) | 7 | — |
| PowerShell (`*.ps1`) | 2 | — |
| JSON (`*.json`) | 1 (`appsettings.template.json`) | — |
| Solution (`*.slnx`) | 1 | — |

**Total source code: ~45,800 LOC across 201 code files.**

---

## 4. Entry Points

| Kind | Path |
|---|---|
| Solution | `TopStepTrader.slnx` |
| WPF startup | `src/TopStepTrader.UI/Program` *(StartupObject in `.vbproj`)* — via `src/TopStepTrader.UI/Infrastructure/AppBootstrapper.vb` (DI composition root) |
| Hosted workers | `Services/Background/TokenRefreshWorker.vb`, `Services/Background/BarIngestionWorker.vb` (both `IHostedService`) |
| Run command | `dotnet run --project src/TopStepTrader.UI/TopStepTrader.UI.vbproj` |
| Build helper | `build7.ps1` |

---

## 5. Config Files

| File | Purpose |
|---|---|
| `src/TopStepTrader.UI/appsettings.template.json` | Shipped template. Copied to `appsettings.json` at setup. Sections: `ProjectX`, `Risk`, `Trading`, `ML`, `Ingestion`, `Personas`, `Claude`. No secrets committed. |
| `.gitignore` | Excludes `appsettings.json`, `bin/`, `obj/`, `.vs/`, DB files. |
| `.gitattributes` | Line-ending normalisation. |

No `.env` / `.env.example` / `.ini` / `.yaml` present — .NET convention uses `appsettings.json`.

**Secret storage:** `ApiKeyStore` (referenced in code) manages credentials outside `appsettings.json`. Per CLAUDE.md: "credentials are managed separately by `ApiKeyStore`."

---

## 6. Strategy / Indicator / Risk Modules

### Strategy files (execution engines + strategies)
| File | Role |
|---|---|
| `Services/Trading/StrategyExecutionEngine.vb` (2,582 LOC) | Main futures engine. Bar-based (1m/5m/15m). Stale-bar guard (3× timeframe), trailing SL ratchet, TP extension on close (≤3 advances), synthetic OCO. |
| `Services/Trading/CryptoStrategyExecutionEngine.vb` | Crypto-specific variant. |
| `Services/Trading/SniperExecutionEngine.vb` | Single-shot entry engine. |
| `Services/Trading/PumpNDumpExecutionEngine.vb` | Pump-n-dump detection engine. |
| `Services/Trading/MultiConfluenceStrategy.vb` | Multi-indicator confluence strategy. |
| `Services/Trading/LultDivergenceStrategy.vb` | Divergence strategy. |
| `Services/Trading/NakedTraderAnalyser.vb` | "Naked chart" (price-action only) analysis. |
| `Services/Trading/TrendAnalysisService.vb` | Trend direction & confidence scoring. |
| `Services/Trading/StrategyParserService.vb` | Strategy DSL parser. |

### Indicator files
| File | Role |
|---|---|
| `ML/Features/TechnicalIndicators.vb` (864 LOC) | ATR, ADX, EMA, RSI, MACD, Bollinger, Stochastic (per category tags in code). |
| `ML/Features/BarFeatureExtractor.vb` | Feature vector builder for ML pipeline. |

### Risk management
| File | Role |
|---|---|
| `Core/Trading/RiskProfile.vb` (154 LOC) | Immutable risk-persona definitions (Lewis/Damian/Joe). |
| `Core/Settings/RiskSettings.vb` | `IOptions<RiskSettings>` bound to `Risk` section. |
| `Services/Personas/PersonaService.vb` (170 LOC) | Runtime-mutable persona cache, SQLite-persisted, `appsettings` fallback. |
| `Core/Enums/RiskHaltReason.vb` | Enumerated halt reasons for the engine. |
| `Data/Entities/RiskEventEntity.vb` | Persisted risk events. |

### Symbol / contract specs
| File | Role |
|---|---|
| `Core/Trading/FavouriteContracts.vb` (254 LOC) | Master instrument catalog — TopStepX ProjectX contract IDs, tick sizes, tick values, min stop ($), Yahoo symbols for MES, MNQ, MGC, MCLE, MYM, MBT, M6E. |
| `Core/Trading/TickMath.vb` (85 LOC) | Pure-function tick ↔ price converters using `Decimal` precision. |
| `Services/Trading/TopStepXInstrumentCatalog.vb` (384 LOC) | API-aware min-stop enforcement with 15-min TTL cache + `FavouriteContracts` fallback. |

---

## 7. Third-Party Dependencies

**NuGet packages referenced across the 7 `.vbproj` files** (all `9.*` unless noted):

| Package | Used by | Role |
|---|---|---|
| `Microsoft.AspNetCore.SignalR.Client` | API | ProjectX SignalR real-time hub |
| `Microsoft.Extensions.Http` | API | Typed `HttpClient` factories |
| `Microsoft.Extensions.Logging` / `.Abstractions` | Core, API, Services, ML, Tests | Logging |
| `Microsoft.Extensions.DependencyInjection` | API, Data, ML, Services, UI | DI container |
| `Microsoft.Extensions.Options` | Core, API, Services | `IOptions<T>` binding |
| `Microsoft.Extensions.Hosting` | Services, UI | `IHost` + `IHostedService` workers |
| `Microsoft.Extensions.Configuration.Json` | UI | `appsettings.json` loader |
| `Polly` 8.* · `Polly.Extensions.Http` 3.* | API | HTTP retry / circuit-breaker |
| `Microsoft.EntityFrameworkCore.Sqlite` | Data, Tests | ORM + SQLite provider |
| `Microsoft.Data.Sqlite` | Tests | In-memory SQLite |
| `Microsoft.ML` 3.* · `Microsoft.ML.FastTree` 3.* | ML | Signal prediction (FastTree boosted trees) |
| `CommunityToolkit.Mvvm` 8.* | UI | `ObservableObject`, `RelayCommand` |
| `xunit` 2.9.* · `xunit.runner.visualstudio` 2.8.* | Tests | Test framework |
| `Moq` 4.20.72 | Tests | Mocking |
| `Microsoft.NET.Test.Sdk` 17.* | Tests | Test host |

**Target framework:** `net10.0` (libs) / `net10.0-windows` (UI, Tests — WPF). `x64` platform. (.NET 10 is pre-release as of this extraction — pin to `net9.0` or wait for GA if retargeting.)

**Commented-out:** `LiveChartsCore.SkiaSharpView.WPF` (charting lib — not active).

---

## 8. Platform / Tech Stack Mismatch vs Mission

The mission brief specified **Tradovate / NinjaTrader / Rithmic** as the target broker APIs. The actual source targets **TopStepX via the ProjectX REST + SignalR API** — a separate TopStep-provided cloud platform. Adaptation notes for Step 2:

- `ProjectXOrderService` is the sole `IOrderService` implementation. Swapping to Tradovate/NinjaTrader/Rithmic requires a new adapter behind the same interface.
- `MarketHubClient` / `UserHubClient` are SignalR-specific. The three mandated brokers use different transports (Tradovate WebSocket JSON, NinjaTrader TCP via ATI/NTDirect, Rithmic SSL binary).
- The mission's `execution/` subfolders (`tradovate/`, `ninjatrader/`, `rithmic/`, `paper/`) are created per spec; TopStepX/ProjectX would warrant its own sibling, **which is the correct home for any extracted adapter**.
- Tech stack is **.NET 10 / VB.NET / WPF**. The mission's canonical structure implies **Python 3.11** (see `pyproject.toml`, `requirements.txt`, Next.js UI). **Extracted logic will have to be re-implemented in Python** if the TopStep AI Trader project is Python-first. Under the "proprietary license" constraint, direct copying is blocked anyway — a clean-room Python reimplementation driven by `HLD.md` / `LLD.md` specs would be both legally and architecturally cleaner.

---

## 9. Secret / Credential Audit

- Initial commit message: *"clean codebase, no history, no secrets."*
- `appsettings.template.json` uses placeholders only.
- `ApiKeyStore` isolates credentials from `appsettings.json`.
- Grep for `api_key`, `secret`, `password`, `token` in the `src/` tree surfaces only interface/parameter names — no literals.

No hard-coded credentials were found in the initial scan.

---

## 10. Documentation Assets

- `HLD.md` (267 lines) — High-Level Design.
- `LLD.md` (829 lines) — Low-Level Design with per-file contract.
- `CLAUDE.md` (299 lines) — AI assistant guide with architecture, persona system, backtest architecture.
- `README.md` (468 lines) — user + dev README with views reference.
- `ADAPTIVE_ENGINE_PLAN.md`, `AI_AUGMENTATION_PLAN.md`, `TICKET_AI_AUGMENTATION.md`, `TODO.md` — forward-looking specs.
- `Day Trading Strategies/` — 26 third-party PDFs/ePubs/DOCX — **third-party copyrighted educational material**; do not redistribute.

---

## 11. Repository Summary

TopStepTrader is a mature (~45,800 LOC) VB.NET/WPF desktop application that trades CME Micro futures via the TopStepX ProjectX API. It ships multi-persona risk profiles (Lewis/Damian/Joe), a full backtest harness (1,728-run Maximum Effort sweeps), ML signal prediction (Microsoft.ML FastTree), Claude AI integration (Haiku for backtest analysis), and a polished MVVM WPF UI.

Its elite strengths — TopStep-specific tick math, API-driven min-stop enforcement, synthetic OCO, stale-bar handling, ATR-adaptive brackets — are **architectural patterns** that can be reimplemented in Python under a clean-room process, independent of direct file copying. A recommendation tree for Phase 4 / Step 2 is provided in `02_TopStepTrader_elite_features.md`.
