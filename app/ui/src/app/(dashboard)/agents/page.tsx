'use client';

import { useState } from 'react';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';
import { AgentGraph } from '@/components/agents/AgentGraph';

type Tab = 'runs' | 'detail' | 'memory';

interface DecisionSummary {
  id: string;
  run_id: string;
  symbol: string;
  direction: string;
  confidence: string;
  target_size_contracts: number;
  emitted_at: string;
}

interface DecisionDetail extends DecisionSummary {
  account_id: string;
  rationale: string;
  risk_flags: string[];
  timeframe_minutes: number;
  source_weights: Record<string, unknown> | null;
  token_usage: number;
}

interface MemorySearchResponse {
  available: boolean;
  reason: string | null;
  hits: Array<{
    id: string;
    symbol: string;
    memory_kind: string;
    summary: string;
    distance: number;
    observed_at: string;
  }>;
}

export default function AgentsPage() {
  const [tab, setTab] = useState<Tab>('runs');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <header>
        <h1 className="text-2xl font-bold text-fg">Agents</h1>
        <p className="text-sm text-fg-muted mt-1">
          9-node LangGraph-shaped debate: 4 analysts → bull/bear debate → trader → 3 risk personas → portfolio manager.
        </p>
      </header>

      <AgentGraph onNodeClick={(id, output) => {
        if (output) {
          setSelectedId(id);
          setTab('detail');
        }
      }} />

      <div className="flex gap-2 border-b border-border">
        {(['runs', 'detail', 'memory'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm uppercase tracking-wider font-semibold border-b-2 transition-colors ${
              tab === t
                ? 'border-accent text-fg'
                : 'border-transparent text-fg-muted hover:text-fg'
            }`}
          >
            {t === 'runs' ? 'Recent runs' : t === 'detail' ? 'Decision detail' : 'Memory browser'}
          </button>
        ))}
      </div>

      {tab === 'runs' && <RunsList onSelect={(id) => { setSelectedId(id); setTab('detail'); }} />}
      {tab === 'detail' && <DecisionDetailPanel id={selectedId} />}
      {tab === 'memory' && <MemoryBrowser />}
    </div>
  );
}


function RunsList({ onSelect }: { onSelect: (id: string) => void }) {
  const runsQuery = useApiQuery<DecisionSummary[]>(['agents', 'runs'], '/api/agents/runs?limit=50');
  if (runsQuery.isError) return <ErrorRow />;
  if (!runsQuery.data) return <LoadingRow />;
  if (runsQuery.data.length === 0) {
    return (
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <p className="text-sm text-fg-muted">
          No agent decisions recorded yet. Agent runs are persisted on every graph execution;
          trigger a run via the API or scheduled engine to see them here.
        </p>
      </section>
    );
  }
  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5">
      <table className="w-full text-sm">
        <thead className="text-micro uppercase tracking-wider text-fg-subtle">
          <tr className="border-b border-border">
            {['When', 'Symbol', 'Direction', 'Confidence', 'Size'].map((h) => (
              <th key={h} className="text-left py-2 px-2">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {runsQuery.data.map((d) => (
            <tr
              key={d.id}
              onClick={() => onSelect(d.id)}
              className="border-b border-border/40 hover:bg-bg-surface/40 cursor-pointer"
            >
              <td className="py-1.5 px-2 font-mono text-xs text-fg-muted whitespace-nowrap">
                {new Date(d.emitted_at).toLocaleString()}
              </td>
              <td className="py-1.5 px-2 font-semibold">{d.symbol}</td>
              <td className={`py-1.5 px-2 font-mono ${d.direction === 'long' ? 'text-positive' : d.direction === 'short' ? 'text-negative' : 'text-fg-muted'}`}>
                {d.direction}
              </td>
              <td className="py-1.5 px-2 font-mono tabular">{d.confidence}</td>
              <td className="py-1.5 px-2 font-mono tabular">{d.target_size_contracts}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function DecisionDetailPanel({ id }: { id: string | null }) {
  const detailQuery = useApiQuery<DecisionDetail>(
    ['agents', 'decision', id ?? ''],
    id ? `/api/agents/decisions/${id}` : '',
    { enabled: Boolean(id) },
  );
  if (!id) {
    return (
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <p className="text-sm text-fg-muted">Select a run from "Recent runs" to see its detail.</p>
      </section>
    );
  }
  if (detailQuery.isError) return <ErrorRow />;
  if (!detailQuery.data) return <LoadingRow />;
  const d = detailQuery.data;
  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5 space-y-3">
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-sm">
        <Field label="Symbol" value={d.symbol} />
        <Field label="Direction" value={d.direction} tone={d.direction === 'long' ? 'positive' : d.direction === 'short' ? 'negative' : 'muted'} />
        <Field label="Confidence" value={d.confidence} />
        <Field label="Size" value={String(d.target_size_contracts)} />
        <Field label="Tokens" value={String(d.token_usage)} />
      </div>
      <div>
        <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">Rationale</div>
        <pre className="text-xs text-fg whitespace-pre-wrap font-mono bg-bg-surface/30 p-3 rounded-md">{d.rationale}</pre>
      </div>
      {d.risk_flags.length > 0 && (
        <div>
          <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">Risk flags</div>
          <div className="flex flex-wrap gap-2">
            {d.risk_flags.map((f) => (
              <span key={f} className="inline-flex rounded-full border border-warning/40 bg-warning/10 text-warning px-2 py-0.5 text-micro uppercase tracking-wider">
                {f}
              </span>
            ))}
          </div>
        </div>
      )}
      {d.source_weights && (
        <div>
          <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">Source weights (ensemble fusion)</div>
          <pre className="text-xs font-mono bg-bg-surface/30 p-3 rounded-md">{JSON.stringify(d.source_weights, null, 2)}</pre>
        </div>
      )}
    </section>
  );
}

function Field({ label, value, tone }: { label: string; value: string; tone?: 'positive' | 'negative' | 'muted' }) {
  const color = tone === 'positive' ? 'text-positive' : tone === 'negative' ? 'text-negative' : tone === 'muted' ? 'text-fg-muted' : 'text-fg';
  return (
    <div>
      <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">{label}</div>
      <div className={`font-mono tabular text-sm ${color}`}>{value}</div>
    </div>
  );
}

function MemoryBrowser() {
  const [query, setQuery] = useState('');
  const [symbol, setSymbol] = useState('');
  const mut = useApiMutation<MemorySearchResponse, { query: string; symbol?: string; k: number }>(
    '/api/agents/memory/search',
  );

  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5 space-y-4">
      <p className="text-xs text-fg-muted">
        Semantic search over stored agent lessons + decisions via pgvector cosine. Requires OPENAI_API_KEY for the embedding
        step; without it the endpoint returns <code className="font-mono">available=false</code> and no results.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
        <label className="flex flex-col gap-1 sm:col-span-3">
          <span className="text-micro uppercase tracking-wider text-fg-subtle">Query</span>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. NQ breakout after FOMC"
            className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg"
          />
        </label>
        <label className="flex flex-col gap-1 sm:col-span-1">
          <span className="text-micro uppercase tracking-wider text-fg-subtle">Symbol (optional)</span>
          <input
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg font-mono"
          />
        </label>
        <button
          disabled={!query || mut.isPending}
          onClick={() => mut.mutate({ query, symbol: symbol || undefined, k: 5 })}
          className="rounded-md bg-accent text-bg-invert font-semibold px-4 py-2 text-sm disabled:opacity-40"
        >
          Search
        </button>
      </div>
      {mut.data && !mut.data.available && (
        <div className="rounded-md border border-warning/40 bg-warning/10 text-warning text-sm p-3">
          Search unavailable — {mut.data.reason}
        </div>
      )}
      {mut.data && mut.data.available && (
        <div className="space-y-2">
          {mut.data.hits.length === 0 ? (
            <p className="text-sm text-fg-muted">No matches.</p>
          ) : (
            mut.data.hits.map((h) => (
              <div key={h.id} className="rounded-md border border-border bg-bg-surface/30 p-3">
                <div className="flex items-center justify-between mb-1">
                  <div className="text-xs font-mono text-fg-muted">
                    {h.memory_kind} · {h.symbol} · {new Date(h.observed_at).toLocaleString()}
                  </div>
                  <div className="text-micro font-mono tabular text-fg-subtle">
                    distance {h.distance.toFixed(4)}
                  </div>
                </div>
                <pre className="text-xs whitespace-pre-wrap font-mono">{h.summary}</pre>
              </div>
            ))
          )}
        </div>
      )}
    </section>
  );
}

function LoadingRow() {
  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5">
      <p className="text-sm text-fg-muted">Loading…</p>
    </section>
  );
}

function ErrorRow() {
  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5">
      <p className="text-sm text-negative">Failed to load — confirm you are logged in.</p>
    </section>
  );
}
