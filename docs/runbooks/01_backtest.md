# 01 — Running a backtest

## Minimal recipe

```python
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path

from app.core.engine import BacktestEngine
from app.core.pre_trade_simulator import PreTradeSimulator
from app.core.strategy_base import ComposedStrategy, StrategyContext
from compliance.topstep_audit_log import TopStepAuditLog
from data.feeds.csv_feed import CsvFeedConfig, iter_bars
from data.fixtures.nq_1m_sample import generate_nq_1m, write_nq_1m_csv
from data.instruments.instrument_catalog import load_catalog_from_yaml
from execution.paper.simulator import BrokerSimulator
from risk.kill_switch.unified_kill_switch import UnifiedKillSwitch
from risk.position_sizing.phase_aware_sizer import AccountPhase, PhaseAwareSizer
from risk.topstep_rules.consistency_rule import ConsistencyRule
from risk.topstep_rules.lifetime_mll import LifetimeMllGuard
from risk.topstep_rules.trailing_drawdown_ledger import TrailingDrawdownLedger


# 1. Data
bars = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=300)
csv = Path("runs/nq_1m.csv")
write_nq_1m_csv(csv, bars)
feed = list(iter_bars(CsvFeedConfig(path=csv, symbol="NQ", timeframe_minutes=1)))

# 2. Instrument spec
catalog = load_catalog_from_yaml(Path("config/symbols/topstep_instruments.yaml"))
nq = catalog.get("NQ")

# 3. Risk layer
tdd = TrailingDrawdownLedger("my-acct", Decimal("50000"), Decimal("3000"))
mll = LifetimeMllGuard("my-acct", Decimal("50000"), Decimal("3500"))
consistency = ConsistencyRule()

class _FakeBroker:
    async def cancel_all_working_orders(self): return 0
    async def flatten_all_positions(self): return 0

class _FakeMfa:
    def verify(self, a, t): return True

kill = UnifiedKillSwitch(broker=_FakeBroker(), mfa_verifier=_FakeMfa())
sizer = PhaseAwareSizer.for_phase(AccountPhase.FUNDED)

# 4. Broker sim
sim = BrokerSimulator(nq, starting_equity=Decimal("50000"))

# 5. Pre-trade simulator
pts = PreTradeSimulator(nq, tdd, mll, consistency)

# 6. Strategy
class MyStrategy(ComposedStrategy):
    strategy_id = "demo"

    def should_long(self, ctx):
        return ctx.bar.close > ctx.bar.open

# 7. Audit log
audit = TopStepAuditLog(path=Path("runs/audit.jsonl"))

# 8. Run
engine = BacktestEngine(
    instrument=nq, strategy=MyStrategy(), broker=sim, sizer=sizer,
    pre_trade=pts, tdd_ledger=tdd, kill_switch=kill, audit_log=audit,
)
result = engine.run(feed)
print(result)
```

## Reading the result

- `result.return_pct` — fractional change in equity.
- `result.max_drawdown_dollars` — peak-to-trough dollar drawdown.
- `result.win_rate` — TP fills / (TP + SL fills).
- `result.vetoes` — risk-gate short-circuits (high numbers mean the risk layer
  was actively protecting you).
- `tdd.snapshot().current_floor` — current Trailing Drawdown floor.
- `audit.tail(n=20)` — last 20 audit records.

## Real historical data (Step 3)

The CSV feed already handles any file with columns
`timestamp, open, high, low, close, volume`. Drop in your NQ 1-minute CSV
from Databento / Polygon / your broker and point `CsvFeedConfig` at it.
