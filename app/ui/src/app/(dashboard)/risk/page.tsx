'use client';

import { useState } from 'react';
import { TopStepRuleGauge } from '@/components/risk/TopStepRuleGauge';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';

interface RiskSnapshot {
  account_id: string;
  phase: 'combine' | 'pa' | 'funded';
  current_equity: string;
  tdd_amount: string;
  tdd_headroom: string;
  mll_amount: string;
  mll_headroom: string;
  consistency_limit_pct: string;
  daily_pnl: string;
  kill_switch_state: 'armed' | 'tripped';
  broker_binding: string;
  snapshot_at: string;
}

interface ComplianceEntry {
  id: string;
  rule: string;
  passed: boolean;
  reason: string | null;
  evaluated_at: string;
}

interface ComplianceLog {
  account_id: string;
  entries: ComplianceEntry[];
  total: number;
}

interface SimVerdict {
  approved: boolean;
  vetoes: string[];
  projected_equity_on_stop: string;
  projected_risk_dollars: string;
}

interface KillSwitchStatus {
  state: 'armed' | 'tripped';
  last_reason: string | null;
  last_tripped_at: string | null;
}

export default function RiskPage() {
  const snapshotQuery = useApiQuery<RiskSnapshot>(
    ['risk', 'snapshot'],
    '/api/risk/snapshot',
    { refetchInterval: 5_000 },
  );
  const logQuery = useApiQuery<ComplianceLog>(
    ['risk', 'compliance-log'],
    '/api/risk/compliance-log?limit=50',
  );
  const ksQuery = useApiQuery<KillSwitchStatus>(
    ['risk', 'kill-switch'],
    '/api/risk/kill-switch',
    { refetchInterval: 3_000 },
  );

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <header>
        <h1 className="text-2xl font-bold text-fg">Risk Management</h1>
        <p className="text-sm text-fg-muted mt-1">
          TopStep TDD, MLL, and consistency headroom. Kill switch here trips the whole stack.
        </p>
      </header>

      {/* Gauges */}
      {snapshotQuery.data ? (
        <GaugeRow snapshot={snapshotQuery.data} />
      ) : snapshotQuery.isError ? (
        <ErrorCard label="risk snapshot" />
      ) : (
        <LoadingCard />
      )}

      {/* Pre-trade simulator */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Pre-trade simulator</h2>
        <p className="text-xs text-fg-muted mt-1 mb-4">
          Projects worst-case TDD / MLL impact. Verdict is advisory; the full risk gate runs on every real order.
        </p>
        <PreTradeSimulator />
      </section>

      {/* Kill switch */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Kill Switch</h2>
        {ksQuery.data && <KillSwitchCard status={ksQuery.data} />}
      </section>

      {/* Compliance log */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Compliance log</h2>
        {logQuery.data ? (
          <ComplianceTable entries={logQuery.data.entries} />
        ) : logQuery.isError ? (
          <ErrorCard label="compliance log" />
        ) : (
          <LoadingCard />
        )}
      </section>
    </div>
  );
}

function GaugeRow({ snapshot }: { snapshot: RiskSnapshot }) {
  const equity = parseFloat(snapshot.current_equity);
  const tddFloor = equity - parseFloat(snapshot.tdd_headroom);
  const mllFloor = equity - parseFloat(snapshot.mll_headroom);
  const dailyPnlPct = equity > 0 ? Math.abs(parseFloat(snapshot.daily_pnl)) / equity * 100 : 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <GaugeCard>
        <TopStepRuleGauge label="Trailing Drawdown" value={equity} floor={tddFloor} unit="$" />
      </GaugeCard>
      <GaugeCard>
        <TopStepRuleGauge label="Max Loss Limit" value={equity} floor={mllFloor} unit="$" />
      </GaugeCard>
      <GaugeCard>
        <TopStepRuleGauge
          label="Daily P&L share"
          value={parseFloat(snapshot.consistency_limit_pct) - dailyPnlPct}
          floor={0}
          unit="%"
        />
      </GaugeCard>
    </div>
  );
}

function GaugeCard({ children }: { children: React.ReactNode }) {
  return <div className="rounded-md border border-border bg-bg-elevated p-5">{children}</div>;
}

function LoadingCard() {
  return <div className="rounded-md border border-border bg-bg-elevated p-5 text-sm text-fg-muted">Loading…</div>;
}

function ErrorCard({ label }: { label: string }) {
  return (
    <div className="rounded-md border border-negative/40 bg-negative/10 p-5 text-sm text-negative">
      Failed to load {label}. Confirm you are logged in and the API is reachable.
    </div>
  );
}

function ComplianceTable({ entries }: { entries: ComplianceEntry[] }) {
  if (entries.length === 0) {
    return <p className="text-sm text-fg-muted">No compliance events yet.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-micro uppercase tracking-wider text-fg-subtle">
          <tr className="border-b border-border">
            <th className="text-left py-2 px-2">When</th>
            <th className="text-left py-2 px-2">Rule</th>
            <th className="text-left py-2 px-2">Result</th>
            <th className="text-left py-2 px-2">Reason</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((e) => (
            <tr key={e.id} className="border-b border-border/50 hover:bg-bg-surface/40">
              <td className="py-2 px-2 font-mono tabular text-xs text-fg-muted whitespace-nowrap">
                {new Date(e.evaluated_at).toLocaleString()}
              </td>
              <td className="py-2 px-2">{e.rule}</td>
              <td className={`py-2 px-2 font-mono text-xs ${e.passed ? 'text-positive' : 'text-negative'}`}>
                {e.passed ? 'PASS' : 'FAIL'}
              </td>
              <td className="py-2 px-2 text-xs text-fg-muted">{e.reason ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PreTradeSimulator() {
  const [form, setForm] = useState({
    symbol: 'MES',
    direction: 'long' as 'long' | 'short',
    contracts: 1,
    entry_price: '5000',
    stop_ticks: 8,
  });
  const mut = useApiMutation<SimVerdict, typeof form>('/api/risk/simulate');

  return (
    <div className="grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
      <LabeledInput label="Symbol" value={form.symbol} onChange={(v) => setForm({ ...form, symbol: v.toUpperCase() })} />
      <LabeledSelect
        label="Direction"
        value={form.direction}
        options={[
          { value: 'long', label: 'Long' },
          { value: 'short', label: 'Short' },
        ]}
        onChange={(v) => setForm({ ...form, direction: v as 'long' | 'short' })}
      />
      <LabeledInput
        label="Contracts"
        value={String(form.contracts)}
        onChange={(v) => setForm({ ...form, contracts: Math.max(1, parseInt(v || '1')) })}
      />
      <LabeledInput
        label="Entry price"
        value={form.entry_price}
        onChange={(v) => setForm({ ...form, entry_price: v })}
      />
      <LabeledInput
        label="Stop ticks"
        value={String(form.stop_ticks)}
        onChange={(v) => setForm({ ...form, stop_ticks: Math.max(1, parseInt(v || '1')) })}
      />
      <button
        onClick={() => mut.mutate(form)}
        disabled={mut.isPending}
        className="rounded-md bg-accent text-bg-invert font-semibold px-4 py-2 text-sm hover:opacity-90 disabled:opacity-40"
      >
        Simulate
      </button>
      {mut.data && (
        <div className="col-span-full mt-3">
          <div
            className={`rounded-md px-4 py-3 text-sm border ${
              mut.data.approved
                ? 'border-positive/40 bg-positive/10 text-positive'
                : 'border-negative/40 bg-negative/10 text-negative'
            }`}
          >
            <div className="font-semibold uppercase tracking-wider text-micro mb-1">
              {mut.data.approved ? 'PASS' : 'BLOCK'}
            </div>
            <div className="font-mono text-xs">
              projected equity on stop: ${mut.data.projected_equity_on_stop} · risk ${mut.data.projected_risk_dollars}
            </div>
            {mut.data.vetoes.length > 0 && (
              <ul className="list-disc ml-5 mt-2 text-xs">
                {mut.data.vetoes.map((v, i) => (
                  <li key={i}>{v}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
      {mut.isError && (
        <div className="col-span-full text-xs text-negative">
          Simulation request failed. Check auth + backend.
        </div>
      )}
    </div>
  );
}

function LabeledInput({
  label, value, onChange,
}: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-micro uppercase tracking-wider text-fg-subtle">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm font-mono tabular text-fg focus:outline-none focus:ring-1 focus:ring-accent"
      />
    </label>
  );
}

function LabeledSelect({
  label, value, options, onChange,
}: { label: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-micro uppercase tracking-wider text-fg-subtle">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg focus:outline-none focus:ring-1 focus:ring-accent"
      >
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

function KillSwitchCard({ status }: { status: KillSwitchStatus }) {
  const [reason, setReason] = useState('');
  const [mfa, setMfa] = useState('');
  const mut = useApiMutation<unknown, { reason: string; mfa_code?: string }>('/api/risk/kill-switch/trip');
  const tripped = status.state === 'tripped';

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <span
          className={`inline-flex items-center rounded-full px-3 py-0.5 text-micro uppercase tracking-wider font-semibold ${
            tripped
              ? 'bg-negative/20 text-negative border border-negative/40'
              : 'bg-positive/20 text-positive border border-positive/40'
          }`}
        >
          {tripped ? 'Tripped' : 'Armed'}
        </span>
        {status.last_tripped_at && (
          <span className="text-xs text-fg-muted">
            Last trip: {new Date(status.last_tripped_at).toLocaleString()} · {status.last_reason}
          </span>
        )}
      </div>
      {!tripped && (
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
          <div className="sm:col-span-3">
            <LabeledInput label="Reason (required)" value={reason} onChange={setReason} />
          </div>
          <LabeledInput label="MFA code (if enrolled)" value={mfa} onChange={setMfa} />
          <button
            onClick={() => mut.mutate({ reason, mfa_code: mfa || undefined })}
            disabled={!reason || mut.isPending}
            className="rounded-md bg-negative text-fg-invert font-semibold px-4 py-2 text-sm hover:opacity-90 disabled:opacity-40"
          >
            Engage Kill Switch
          </button>
        </div>
      )}
      {mut.isSuccess && (
        <div className="text-xs text-positive">Kill switch engaged. Stack will reject new orders.</div>
      )}
      {mut.isError && (
        <div className="text-xs text-negative">Engage failed. Admin role + MFA required.</div>
      )}
    </div>
  );
}
