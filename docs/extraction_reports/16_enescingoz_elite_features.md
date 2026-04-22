# 16 — enescingoz/TradingAgents Elite Features (top 10)

**Source licence:** Apache-2.0 — permissive, attribution required.
**License posture:** clean-room re-shape with source attribution headers for
every ported module.

---

## 1. LangGraph StateGraph orchestrator

- **Source:** `tradingagents/graph/trading_graph.py` + `graph/setup.py`.
- **Essence:** typed state dict + per-agent node functions + conditional
  edges compiled into a runnable graph.
- **Destination:** `app/services/agents/graph.py`.
- **Adaptation:** replace their `DEFAULT_CONFIG` with our Pydantic
  `AgentServiceSettings`; enforce **output validation**: every node returns
  a typed Pydantic payload, not a free-form dict.

## 2. Four specialised analyst agents

- **Source:** `agents/analysts/{market,fundamentals,news,social_media}_analyst.py`.
- **Essence:** each agent has a curated system prompt + tool set +
  structured output schema.
- **Destination:** `app/services/agents/nodes/analysts/*.py`.
- **Adaptation:** **futures-first prompts.** Replace equity-centric
  language with futures-specific (CME micros, TopStep rules, tick values).
  Tools are swapped: our data service feeds them, not their yfinance / AV
  connectors.

## 3. Bull vs Bear researcher debate

- **Source:** `agents/researchers/{bull,bear}_researcher.py`.
- **Essence:** two adversarial agents argue for/against the current thesis
  over N rounds; research manager arbitrates.
- **Destination:** `app/services/agents/nodes/researchers/*.py` +
  `app/services/agents/nodes/managers/research_manager.py`.
- **Adaptation:** rounds are bounded (default 2). Each round's transcript
  is stored for audit + reflection.

## 4. Trader synthesiser

- **Source:** `agents/trader/trader.py`.
- **Essence:** consumes the debate, emits a directional decision with
  rationale + confidence.
- **Destination:** `app/services/agents/nodes/trader.py`.
- **Adaptation:** the output is a strict Pydantic `AgentDecision`
  (symbol, direction, confidence, rationale, risk_flags, timeframe). The
  downstream risk service **never sees a free-form dict**.

## 5. Multi-round risk debate (aggressive / conservative / neutral)

- **Source:** `agents/risk_mgmt/*.py`.
- **Essence:** three personality-bounded debators weigh the proposed trade
  from their respective risk lenses; a portfolio-manager agent adjudicates.
- **Destination:** `app/services/agents/nodes/risk/*.py`.
- **Adaptation:** the **TopStep rule engine (Step 1) remains supreme** —
  this LLM debate is an *advisory* layer that can recommend reducing size
  or aborting, but cannot *increase* risk beyond deterministic rule gates.

## 6. Reflection loop with memory

- **Source:** `graph/reflection.py` + `agents/utils/memory.py`.
- **Essence:** post-trade, the system re-examines the decision vs outcome
  and writes a `Lesson` into memory. Next decision retrieves similar
  lessons via BM25 / vector search.
- **Destination:** `app/services/agents/memory/*.py` +
  `agent_memory` pgvector table.
- **Adaptation:** persistent via PostgreSQL pgvector (Postgres 16 +
  `pgvector` extension); embeddings via Anthropic or OpenAI embedding APIs.

## 7. Conditional edges (cost guard)

- **Source:** `graph/conditional_logic.py`.
- **Essence:** skip LLM calls when inputs are stale / empty / cached.
- **Destination:** `app/services/agents/graph.py` conditional helpers.
- **Adaptation:** extend to a hard **token-budget guard**: if the per-run
  token spend crosses a configurable ceiling, graph short-circuits to HOLD.

## 8. Multi-provider LLM adapters

- **Source:** `tradingagents/llm_clients/`.
- **Essence:** identical node can be driven by Claude / GPT-4o / Gemini.
- **Destination:** `app/services/agents/llm/{anthropic,openai,google}.py`
  behind a single `LLMClient` Protocol.
- **Adaptation:** Anthropic Claude is **primary**, OpenAI GPT-4o
  **fallback**. Failover is explicit: on 5xx or rate-limit, route to
  secondary with audit trail.

## 9. Dataflow connectors (Alpha Vantage + yfinance + stockstats)

- **Source:** `tradingagents/dataflows/*.py`.
- **Essence:** pull OHLCV, news, fundamentals, indicators from public APIs.
- **Destination:** **runtime-optional**. Our data service (Step 2+3) is
  the primary feed. Alpha Vantage + yfinance used for *news + fundamentals*
  when the primary data feed lacks that surface — e.g. headline ingestion
  for the news analyst.
- **Adaptation:** wrapped in `data/external/` with API-key-vault access.

## 10. Reflection signal processor

- **Source:** `graph/signal_processing.py`.
- **Essence:** aggregates analyst outputs into a single signal vector.
- **Destination:** `app/services/agents/signal_processor.py`.
- **Adaptation:** feeds directly into `ml/ensemble/meta_controller.py`
  (Step 3 target) alongside DRL / Kronos / rule-based votes.

---

## Integration contract (this is the gate every agent output crosses)

```python
class AgentDecision(BaseModel):
    run_id: UUID
    symbol: str
    direction: Literal["long", "short", "flat", "hold"]
    confidence: Decimal        # 0..1
    target_size_contracts: int # may be 0 (advisory only)
    rationale: str             # human-readable summary
    risk_flags: list[str]      # e.g. ["near_tdd", "news_blackout_soon"]
    timeframe_minutes: int     # intended holding horizon
    debate_transcript_id: UUID # back-reference to stored debate
    emitted_at: datetime
```

Every `AgentDecision` passes through **`app/core/pre_trade_simulator.py`**
(Step 2) before reaching the execution layer. No exceptions.

---

## Copy ledger

| Category | Count |
|---|---|
| Files to re-shape with attribution (Apache-2.0) | ~12 (agent prompts + graph wiring) |
| Files runtime-only (external data connectors) | ~5 (Alpha Vantage + yfinance, optional deps) |
| Files dropped (backtrader-tied) | ~2 |
