# 00 — First run

Quick-start for a developer with a fresh clone.

## Prereqs

- Windows 10/11 or macOS or Linux
- Python **3.11+** (tested on 3.14.3)
- Git

## Setup

```bash
# From the project root:
python -m pip install -r requirements.txt
```

This installs: `pydantic`, `pyyaml`, `httpx`, `tenacity`, `anthropic`,
`pytest`, `pytest-asyncio`, `pytest-cov`, `freezegun`.

No GPL libraries install by default. No network calls are made at test time.

## Verify install

```bash
python -m pytest tests/unit -q
```

Expected: all tests pass (currently **434 tests across Step 1 + Step 2**).

## Run the end-to-end backtest

```bash
python -m pytest tests/e2e -v -s
```

You will see a printed summary including `starting_equity`, `ending_equity`,
`return_pct`, `max_drawdown`, and `tdd_floor_final`. Compliance is enforced:
if TDD were ever breached during the run, the test would fail.

## Create your first strategy

1. Copy `tests/e2e/test_backtest_end_to_end.py::MomentumCrossStrategy` as a template.
2. Override `should_long` / `should_short` / `stop_loss_ticks` / `take_profit_ticks`.
3. Run it through `BacktestEngine` with the same wiring shown in the e2e test.

## Account setup

1. Copy `.env.example` to `.env`.
2. Set `TOPSTEP_ACCOUNT_PHASE=combine` (or `pa` / `funded`).
3. Set `TOPSTEP_ACCOUNT_SIZE` to your account's starting balance.
4. **Do not commit .env.** It is gitignored.

Broker credentials (Tradovate / Rithmic) are only needed in Step 3 when live
adapters ship. Step 2 runs fully on the paper simulator.
