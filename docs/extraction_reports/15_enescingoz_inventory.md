# 15 — enescingoz/TradingAgents Inventory

**Source:** https://github.com/enescingoz/TradingAgents.git
**Clone:** `_source_repos/enescingoz_TradingAgents` (shallow, depth=1)
**License:** **Apache 2.0** — permissive, extraction allowed with attribution.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

---

## License implication

Apache 2.0 allows us to copy source with attribution and relicensing under
compatible licences. Our project retains its internal licence; Apache-2.0
code we port carries the `SOURCE:` header mandated by our audit rule.

One caveat: their `pyproject.toml` lists `backtrader>=1.9.78.123` as a
dependency. We do **not** inherit that dep — our clean-room engine already
covers the backtest loop, and backtrader is GPL-3 (see Step 2 licence
posture). Ported code that relied on backtrader must be adapted to our
engine.

---

## Directory tree (2 levels)

```
enescingoz_TradingAgents/
├── LICENSE                      (Apache-2.0)
├── README.md
├── pyproject.toml
├── requirements.txt
├── main.py
├── test.py
├── assets/
├── cli/                         (typer CLI)
├── tests/
├── tradingagents/
│   ├── __init__.py
│   ├── default_config.py
│   ├── agents/
│   │   ├── analysts/
│   │   │   ├── fundamentals_analyst.py
│   │   │   ├── market_analyst.py
│   │   │   ├── news_analyst.py
│   │   │   └── social_media_analyst.py
│   │   ├── researchers/
│   │   │   ├── bull_researcher.py
│   │   │   └── bear_researcher.py
│   │   ├── managers/
│   │   │   ├── portfolio_manager.py
│   │   │   └── research_manager.py
│   │   ├── risk_mgmt/
│   │   │   ├── aggressive_debator.py
│   │   │   ├── conservative_debator.py
│   │   │   └── neutral_debator.py
│   │   ├── trader/
│   │   │   └── trader.py
│   │   └── utils/
│   │       ├── agent_states.py
│   │       ├── agent_utils.py
│   │       ├── core_stock_tools.py
│   │       ├── fundamental_data_tools.py
│   │       ├── memory.py
│   │       ├── news_data_tools.py
│   │       └── technical_indicators_tools.py
│   ├── dataflows/
│   │   ├── alpha_vantage*.py
│   │   ├── y_finance.py
│   │   ├── yfinance_news.py
│   │   ├── stockstats_utils.py
│   │   ├── config.py
│   │   ├── interface.py
│   │   └── utils.py
│   ├── graph/
│   │   ├── conditional_logic.py
│   │   ├── propagation.py
│   │   ├── reflection.py
│   │   ├── setup.py
│   │   ├── signal_processing.py
│   │   └── trading_graph.py
│   └── llm_clients/
└── uv.lock
```

## Dependencies (key)

`langgraph>=0.4.8` (primary orchestration) · `langchain-core>=0.3.81` ·
`langchain-anthropic>=0.3.15` · `langchain-openai>=0.3.23` ·
`langchain-google-genai>=2.1.5` · `langchain-experimental` · `pandas` ·
`redis` · `yfinance` · `stockstats` · `rank-bm25` · `typer` · `rich` ·
`questionary` · `parsel` · **backtrader (GPL — we skip this)**.

## Entry points

| Path | Role |
|---|---|
| `main.py` | Demo runner |
| `cli/main.py` | Typer CLI (`tradingagents` command) |
| `tradingagents/graph/trading_graph.py` | `TradingAgentsGraph` — main LangGraph orchestrator |
| `tradingagents/default_config.py` | Default configuration (LLM providers, models, memory backend) |

## Agent roster (10 agents)

| Agent | Role |
|---|---|
| MarketAnalyst | Technical + price-action signal extraction |
| FundamentalsAnalyst | Fundamentals data assessment |
| NewsAnalyst | News ingestion + sentiment |
| SocialMediaAnalyst | Retail sentiment scraping |
| BullResearcher | Pro-long debater |
| BearResearcher | Pro-short debater |
| ResearchManager | Synthesises bull/bear debate |
| Trader | Issues trade decision |
| ResearchManager / PortfolioManager | Portfolio-level allocation |
| Aggressive / Conservative / Neutral Debator | Risk management debate |

## Graph structure (qualitative)

* LangGraph StateGraph ties all agents through typed state (`agent_states.py`).
* **Conditional edges** (`conditional_logic.py`) skip agents when their
  inputs are empty / stale.
* **Propagation** (`propagation.py`) threads data dependencies.
* **Reflection** (`reflection.py`) post-trade self-critique → written to memory.
* **Signal processing** (`signal_processing.py`) combines analyst outputs.
* **Setup** (`setup.py`) wires the graph and compiles it.

## Elite feature shortlist (top 10)

1. **LangGraph StateGraph** — declarative multi-agent graph with typed state dicts.
2. **4 specialised analyst agents** — split market / fundamentals / news / social sentiment into independent roles.
3. **Bull vs Bear researcher debate** — explicit adversarial reasoning loop.
4. **Trader synthesiser** — takes the debate transcript, outputs a BUY/HOLD/SELL + rationale.
5. **Multi-round risk debate (aggressive / conservative / neutral)** — meta-level risk adjudication before trade exits the graph.
6. **Reflection loop + memory** — post-trade critique feeds a persistent memory the next run consults.
7. **Conditional edges** — skip LLM calls when inputs are stale / empty (cost + latency saver).
8. **LLM-provider adapters** — Anthropic / OpenAI / Google Gemini, configurable per node.
9. **Dataflow connectors** — Alpha Vantage (fundamentals, indicator, news, stock), yfinance (prices + news), stockstats (indicators).
10. **CLI with Rich + Typer + Questionary** — interactive mode for manual testing and inspection.

## Copy decision

**COPY-ABLE with attribution (Apache-2.0 header + SOURCE: line).** The
agent prompts + graph wiring + memory/reflection patterns port cleanly;
dataflow connectors become runtime-optional (our own data layer already
handles OHLCV). backtrader references are dropped — our engine takes over.
