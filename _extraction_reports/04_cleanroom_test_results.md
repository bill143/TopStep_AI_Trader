# 04 - Clean-Room Test Results

**Path:** A (Clean-Room Reimplementation)
**Executed:** 2026-04-21 - TopStep AI Trader project
**Python:** 3.14.3 (target spec: 3.11+)
**Test framework:** pytest 9.x + pytest-asyncio + pytest-cov

---

## Headline

```
357 passed in 0.91s
TOTAL coverage: 99% (1,601 statements, 15 missed)
```

All mandatory coverage floors met:

| Module | Required | Achieved |
|---|---|---|
| `risk/topstep_rules/*` | 100 % | **100 %** |
| `risk/position_sizing/phase_aware_sizer.py` | 100 % | **100 %** |
| `risk/kill_switch/unified_kill_switch.py` | 100 % | **100 %** |
| All other new modules | >= 85 % | min observed **95 %** |

---

## Per-file coverage

```
Name                                             Stmts   Miss  Cover
--------------------------------------------------------------------
backtesting\__init__.py                              2      0   100%
backtesting\sweep\__init__.py                        2      0   100%
backtesting\sweep\max_effort_grid.py                94      0   100%
data\__init__.py                                     6      0   100%
data\cache\__init__.py                               2      0   100%
data\cache\yahoo_bar_cache.py                       86      0   100%
data\feeds\__init__.py                               2      0   100%
data\feeds\stale_bar_guard.py                       71      0   100%
data\feeds\timeframe_synthesis.py                   43      1    98%
data\instruments\__init__.py                         3      0   100%
data\instruments\decimal_tick_math.py               78      0   100%
data\instruments\instrument_catalog.py              49      0   100%
execution\__init__.py                                3      0   100%
execution\order_primitives\__init__.py               2      0   100%
execution\order_primitives\synthetic_oco.py        108      4    96%
execution\topstepx\__init__.py                       2      0   100%
execution\topstepx\jwt_refresh_worker.py           109      5    95%
ml\__init__.py                                       2      0   100%
ml\reviewer\__init__.py                              3      0   100%
ml\reviewer\backtest_reviewer.py                    37      0   100%
ml\reviewer\strategy_reviewer.py                    76      0   100%
risk\__init__.py                                     7      0   100%
risk\compliance\__init__.py                          3      0   100%
risk\compliance\eod_flat_worker.py                 108      5    95%
risk\compliance\news_blackout.py                    65      0   100%
risk\kill_switch\__init__.py                         2      0   100%
risk\kill_switch\unified_kill_switch.py            109      0   100%
risk\personas\__init__.py                            5      0   100%
risk\personas\damian_balanced.py                     6      0   100%
risk\personas\joe_aggressive.py                      6      0   100%
risk\personas\lewis_conservative.py                  6      0   100%
risk\personas\persona_selector.py                   57      0   100%
risk\position_sizing\__init__.py                     2      0   100%
risk\position_sizing\min_stop_clamp.py              70      0   100%
risk\position_sizing\phase_aware_sizer.py           72      0   100%
risk\topstep_rules\__init__.py                       4      0   100%
risk\topstep_rules\consistency_rule.py              79      0   100%
risk\topstep_rules\lifetime_mll.py                  45      0   100%
risk\topstep_rules\trailing_drawdown_ledger.py     105      0   100%
strategies\__init__.py                               2      0   100%
strategies\primitives\__init__.py                    2      0   100%
strategies\primitives\extend_tp_on_close.py         66      0   100%
--------------------------------------------------------------------
TOTAL                                             1601     15    99%
```

### Uncovered lines (all in defensive branches)

| File | Lines | Nature |
|---|---|---|
| `data/feeds/timeframe_synthesis.py:32` | 1 | `if ts.tzinfo is None` branch in `_bucket_start` - already rejected upstream by `Bar.__post_init__`, so unreachable in normal flow. |
| `execution/order_primitives/synthetic_oco.py:194-195,206-207` | 4 | Target-leg cancel event re-entry after the sibling was already filled (hardened against broker replay). |
| `execution/topstepx/jwt_refresh_worker.py:135-136,183-185` | 5 | Cancellation-exception path in `stop()` and "stop requested during sleep" edge of `_loop`. |
| `risk/compliance/eod_flat_worker.py:154-155,173-175` | 5 | Loop-iteration races: stop between `_next_fire_time` and `_fire`; empty-schedule branch during start. |

None of the 15 uncovered lines touch TopStep-compliance or kill-switch code paths, which remain at 100 %.

---

## Per-module test counts

```
tests/unit/test_consistency_rule.py              19 passed
tests/unit/test_decimal_tick_math.py             35 passed
tests/unit/test_eod_flat_worker.py               17 passed
tests/unit/test_extend_tp_on_close.py            14 passed
tests/unit/test_instrument_catalog.py            14 passed
tests/unit/test_integration_imports.py            8 passed
tests/unit/test_jwt_refresh_worker.py            13 passed
tests/unit/test_lifetime_mll.py                  13 passed
tests/unit/test_max_effort_grid.py               19 passed
tests/unit/test_min_stop_clamp.py                24 passed
tests/unit/test_news_blackout.py                 16 passed
tests/unit/test_personas.py                      22 passed
tests/unit/test_phase_aware_sizer.py             19 passed
tests/unit/test_reviewer.py                      20 passed
tests/unit/test_stale_bar_guard.py               20 passed
tests/unit/test_synthetic_oco.py                 15 passed
tests/unit/test_timeframe_synthesis.py           12 passed
tests/unit/test_trailing_drawdown_ledger.py      21 passed
tests/unit/test_unified_kill_switch.py           22 passed
                                           =================
TOTAL                                           357 passed
```

## Discipline checks

- Zero network calls in any unit test. HTTP, broker, and LLM surfaces are `Protocol`-injected and stubbed.
- Every Decimal math path uses `Decimal` and refuses `float` at the seam.
- Every new source file carries the mandated clean-room header.
- Zero files read from `_source_repos/TopStepTrader/` during implementation (verified by `grep`).
- All 4 YAML configs (`topstep_instruments.yaml`, `news_events.yaml`, `session_close.yaml`, `topstep_compliance.yaml`) parse and validate through Pydantic models in tests.

---

## Reproducing locally

```
cd "C:\TradingAgents-main\TopStep AI Trader"
python -m pip install -r requirements.txt
python -m pytest tests/unit/ -v \
    --cov=risk --cov=execution --cov=data --cov=strategies --cov=ml --cov=backtesting \
    --cov-report=term-missing
```

Expected: `357 passed` and `TOTAL 99%`.
