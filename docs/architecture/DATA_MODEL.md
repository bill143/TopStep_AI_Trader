# Data Model (Mermaid ERD)

Target schema for Step 4 persistence. Every table is Alembic-managed.
`market_data_ticks`, `market_data_bars`, `pnl_snapshots` are TimescaleDB
hypertables. `agent_memory` uses the pgvector extension.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "has"
    USERS ||--o{ API_KEYS_ENCRYPTED : "owns"
    USERS ||--o{ ACCOUNTS : "manages"
    USERS ||--o{ AUDIT_EVENTS : "triggers"

    ACCOUNTS ||--o{ STRATEGIES : "runs"
    ACCOUNTS ||--o{ ORDERS : "places"
    ACCOUNTS ||--o{ PNL_SNAPSHOTS : "produces"
    ACCOUNTS ||--o{ RISK_EVENTS : "records"
    ACCOUNTS ||--o{ TOPSTEP_COMPLIANCE_LOG : "ledgered"

    STRATEGIES ||--o{ AGENT_DECISIONS : "emits"
    AGENT_DECISIONS ||--o{ ORDERS : "sourced-from"
    ORDERS ||--o{ FILLS : "produces"
    ORDERS ||--o{ POSITIONS : "opens"

    AGENT_DECISIONS ||--o{ AGENT_MEMORY : "learns-from"

    USERS {
        uuid id PK
        text email "unique, lower-cased"
        text password_hash
        text role "admin|trader|viewer"
        text mfa_secret_encrypted "nullable, AES-256-GCM"
        bool mfa_enabled
        timestamptz created_at
        timestamptz last_login_at
    }
    SESSIONS {
        uuid id PK
        uuid user_id FK
        text jti "active refresh jti"
        timestamptz issued_at
        timestamptz expires_at
        text ip
        text user_agent
    }
    API_KEYS_ENCRYPTED {
        uuid id PK
        uuid account_id FK
        text broker "tradovate|rithmic|ninjatrader|topstepx"
        text label
        bytea nonce "12 bytes"
        bytea ciphertext
        bytea auth_tag "16 bytes (GCM)"
        timestamptz created_at
        timestamptz rotated_at
        timestamptz last_used_at
    }
    ACCOUNTS {
        uuid id PK
        uuid user_id FK
        text label
        text phase "combine|pa|funded"
        numeric starting_balance
        numeric tdd_amount
        numeric mll_amount
        timestamptz created_at
    }
    SYMBOLS {
        text symbol PK "e.g. NQ, MES"
        text description
        text asset_class
        numeric tick_size
        numeric tick_value
        numeric contract_size
    }
    STRATEGIES {
        uuid id PK
        uuid account_id FK
        text kind "rule|ml|agent|ensemble"
        text name
        jsonb params
        bool enabled
        timestamptz created_at
    }
    AGENT_DECISIONS {
        uuid run_id PK
        uuid account_id FK
        text symbol
        text direction "long|short|flat|hold"
        numeric confidence
        int target_size_contracts
        text rationale
        text[] risk_flags
        int timeframe_minutes
        uuid debate_transcript_id
        timestamptz emitted_at
    }
    ORDERS {
        uuid id PK
        uuid account_id FK
        uuid strategy_id FK "nullable"
        uuid agent_decision_id FK "nullable"
        text symbol
        text direction
        int contracts
        numeric entry_price
        int stop_ticks
        int take_profit_ticks
        text source "strategy|agent|manual|ensemble"
        text status "pending|working|filled|cancelled|rejected"
        timestamptz submitted_at
    }
    FILLS {
        uuid id PK
        uuid order_id FK
        text symbol
        int qty
        numeric price
        numeric pnl
        text kind "entry|stop_loss|take_profit|manual_exit|partial"
        timestamptz at
    }
    POSITIONS {
        uuid id PK
        uuid account_id FK
        text symbol
        int qty
        numeric avg_price
        timestamptz opened_at
        timestamptz last_update_at
    }
    PNL_SNAPSHOTS {
        timestamptz at "hypertable time column"
        uuid account_id FK
        numeric equity
        numeric realised_pnl
        numeric unrealised_pnl
        numeric drawdown
        numeric tdd_floor
        numeric mll_floor
    }
    RISK_EVENTS {
        uuid id PK
        uuid account_id FK
        text kind "tdd|mll|consistency|kill_switch|news_blackout|eod_flat"
        jsonb payload
        timestamptz at
    }
    TOPSTEP_COMPLIANCE_LOG {
        bigint id PK
        uuid account_id FK
        text event "tdd_update|lock_engaged|breach|manual_reset"
        numeric equity
        numeric floor
        timestamptz at
    }
    AGENT_MEMORY {
        uuid id PK
        uuid account_id FK
        text symbol
        text lesson
        vector embedding "pgvector, 1536 dims"
        jsonb metadata
        timestamptz created_at
    }
    AUDIT_EVENTS {
        bigint id PK
        uuid actor_user_id FK
        text action
        jsonb before
        jsonb after
        text ip
        text user_agent
        timestamptz at
    }
    MARKET_DATA_BARS {
        timestamptz at "hypertable time column"
        text symbol
        int timeframe_minutes
        numeric open
        numeric high
        numeric low
        numeric close
        numeric volume
    }
```

## Hypertables

* `market_data_bars`: partition by `at` (1-day chunks).
* `pnl_snapshots`: partition by `at` (1-week chunks).
* `market_data_ticks`: partition by `at` (1-hour chunks) — reserved for Step 4 real-time feeds.

## Indexes (summary)

* `users.email` UNIQUE.
* `sessions(user_id, expires_at)` for fast cleanup.
* `api_keys_encrypted(account_id, broker)` UNIQUE — one active key per broker per account.
* `orders(account_id, submitted_at DESC)` for the orders tape.
* `fills(order_id)` FK + `fills(at DESC)` for tape reads.
* `topstep_compliance_log(account_id, at DESC)` append-only, large.
* `agent_memory USING ivfflat (embedding vector_cosine_ops)` once pgvector is active.

## Step-4 migration plan

Alembic migrations land under `app/migrations/versions/`:

1. `0001_initial_core.py` — users, sessions, accounts, symbols, api_keys_encrypted, audit_events.
2. `0002_trading_core.py` — strategies, orders, fills, positions.
3. `0003_risk_ledger.py` — risk_events, topstep_compliance_log.
4. `0004_timescale_hypertables.py` — market_data_bars, pnl_snapshots hypertable creation.
5. `0005_agents_and_memory.py` — agent_decisions, agent_memory (pgvector extension).
