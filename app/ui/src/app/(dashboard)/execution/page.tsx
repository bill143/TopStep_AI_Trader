'use client';

import { useState } from 'react';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';

interface OrderRow {
  id: string;
  symbol: string;
  direction: string;
  source: string;
  status: string;
  contracts: number;
  entry_price: string;
  stop_ticks: number;
  take_profit_ticks: number;
  broker: string;
  broker_order_id: string | null;
  rejected_reason: string | null;
  emitted_at: string;
  filled_at: string | null;
}

interface PositionRow {
  account_id: string;
  symbol: string;
  qty: number;
  avg_price: string;
  opened_at: string;
  last_update_at: string;
}

interface FillRow {
  id: string;
  order_id: string;
  symbol: string;
  qty: number;
  price: string;
  commission: string;
  pnl: string;
  kind: string;
  at: string;
}

interface ModeResponse {
  account_id: string;
  broker_binding: 'paper' | 'tradovate' | 'rithmic' | 'ninjatrader_observe';
}

export default function ExecutionPage() {
  const ordersQuery = useApiQuery<OrderRow[]>(['execution', 'orders'], '/api/execution/orders?limit=100', {
    refetchInterval: 5_000,
  });
  const positionsQuery = useApiQuery<PositionRow[]>(['execution', 'positions'], '/api/execution/positions', {
    refetchInterval: 5_000,
  });
  const fillsQuery = useApiQuery<FillRow[]>(['execution', 'fills'], '/api/execution/fills?limit=100');
  const modeQuery = useApiQuery<ModeResponse>(['execution', 'mode'], '/api/execution/mode');

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <header className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fg">Execution</h1>
          <p className="text-sm text-fg-muted mt-1">
            Orders, positions, fills. Paper-default; flipping to live requires admin + MFA.
          </p>
        </div>
        {modeQuery.data && <ModeBadge mode={modeQuery.data} />}
      </header>

      <ModeToggle current={modeQuery.data?.broker_binding ?? 'paper'} />

      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Open positions</h2>
        {positionsQuery.data ? <PositionsTable rows={positionsQuery.data} /> : positionsQuery.isError ? <ErrorRow /> : <LoadingRow />}
      </section>

      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Orders (recent 100)</h2>
        {ordersQuery.data ? <OrdersTable rows={ordersQuery.data} /> : ordersQuery.isError ? <ErrorRow /> : <LoadingRow />}
      </section>

      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Fills (recent 100)</h2>
        {fillsQuery.data ? <FillsTable rows={fillsQuery.data} /> : fillsQuery.isError ? <ErrorRow /> : <LoadingRow />}
      </section>

      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-3">Manual order panel</h2>
        <p className="text-xs text-fg-muted">
          Manual order submission through the full ensemble → constitutional → risk-gate pipeline
          lands in Step 4B-2. Use the <code className="font-mono">OrderPipeline</code> service
          directly for programmatic submissions in the meantime.
        </p>
      </section>
    </div>
  );
}

function ModeBadge({ mode }: { mode: ModeResponse }) {
  const isPaper = mode.broker_binding === 'paper';
  return (
    <span
      className={`inline-flex items-center rounded-full px-3 py-0.5 text-micro uppercase tracking-wider font-semibold ${
        isPaper
          ? 'bg-accent/20 text-accent border border-accent/40'
          : 'bg-negative/20 text-negative border border-negative/40'
      }`}
    >
      {mode.broker_binding}
    </span>
  );
}

function ModeToggle({ current }: { current: ModeResponse['broker_binding'] }) {
  const [mfa, setMfa] = useState('');
  const [reason, setReason] = useState('');
  const [targetMode, setTargetMode] = useState<ModeResponse['broker_binding']>(current);
  const mut = useApiMutation<ModeResponse, { broker_binding: string; reason: string; mfa_code?: string }>(
    '/api/execution/mode',
  );

  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5 space-y-3">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Broker binding</h2>
      <p className="text-xs text-fg-muted">
        Paper mode is the default. Any other binding requires admin role + MFA + a written reason and is audit-logged.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
        <label className="flex flex-col gap-1 sm:col-span-1">
          <span className="text-micro uppercase tracking-wider text-fg-subtle">Target</span>
          <select
            value={targetMode}
            onChange={(e) => setTargetMode(e.target.value as ModeResponse['broker_binding'])}
            className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg focus:outline-none focus:ring-1 focus:ring-accent"
          >
            <option value="paper">paper</option>
            <option value="tradovate">tradovate (4B-2)</option>
            <option value="rithmic">rithmic (4B-2)</option>
            <option value="ninjatrader_observe">ninjatrader_observe (4B-2)</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 sm:col-span-2">
          <span className="text-micro uppercase tracking-wider text-fg-subtle">Reason</span>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg focus:outline-none focus:ring-1 focus:ring-accent"
          />
        </label>
        <label className="flex flex-col gap-1 sm:col-span-1">
          <span className="text-micro uppercase tracking-wider text-fg-subtle">MFA (if non-paper)</span>
          <input
            value={mfa}
            onChange={(e) => setMfa(e.target.value)}
            className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg focus:outline-none focus:ring-1 focus:ring-accent font-mono tabular"
          />
        </label>
        <button
          onClick={() => mut.mutate({ broker_binding: targetMode, reason, mfa_code: mfa || undefined })}
          disabled={!reason || mut.isPending || targetMode === current}
          className="rounded-md bg-accent text-bg-invert font-semibold px-4 py-2 text-sm hover:opacity-90 disabled:opacity-40"
        >
          Apply
        </button>
      </div>
      {mut.isError && <div className="text-xs text-negative">Mode change failed. Check role + MFA + reason.</div>}
      {mut.isSuccess && <div className="text-xs text-positive">Mode changed to {mut.data.broker_binding}.</div>}
    </section>
  );
}

function OrdersTable({ rows }: { rows: OrderRow[] }) {
  if (rows.length === 0) return <p className="text-sm text-fg-muted">No orders yet.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-micro uppercase tracking-wider text-fg-subtle">
          <tr className="border-b border-border">
            {['When', 'Symbol', 'Side', 'Qty', 'Entry', 'Stop', 'TP', 'Status', 'Broker', 'Source'].map((h) => (
              <th key={h} className="text-left py-2 px-2">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr key={o.id} className="border-b border-border/40 hover:bg-bg-surface/40">
              <td className="py-1.5 px-2 font-mono text-xs text-fg-muted whitespace-nowrap">
                {new Date(o.emitted_at).toLocaleString()}
              </td>
              <td className="py-1.5 px-2 font-semibold">{o.symbol}</td>
              <td className={`py-1.5 px-2 font-mono ${o.direction === 'long' ? 'text-positive' : 'text-negative'}`}>
                {o.direction}
              </td>
              <td className="py-1.5 px-2 font-mono tabular">{o.contracts}</td>
              <td className="py-1.5 px-2 font-mono tabular">{o.entry_price}</td>
              <td className="py-1.5 px-2 font-mono tabular">{o.stop_ticks}t</td>
              <td className="py-1.5 px-2 font-mono tabular">{o.take_profit_ticks}t</td>
              <td className="py-1.5 px-2">
                <StatusPill status={o.status} />
              </td>
              <td className="py-1.5 px-2 text-xs text-fg-muted">{o.broker}</td>
              <td className="py-1.5 px-2 text-xs text-fg-muted">{o.source}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PositionsTable({ rows }: { rows: PositionRow[] }) {
  if (rows.length === 0) return <p className="text-sm text-fg-muted">Flat.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-micro uppercase tracking-wider text-fg-subtle">
          <tr className="border-b border-border">
            {['Symbol', 'Qty', 'Avg Price', 'Opened', 'Updated'].map((h) => (
              <th key={h} className="text-left py-2 px-2">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={`${p.account_id}:${p.symbol}`} className="border-b border-border/40 hover:bg-bg-surface/40">
              <td className="py-1.5 px-2 font-semibold">{p.symbol}</td>
              <td className={`py-1.5 px-2 font-mono tabular ${p.qty > 0 ? 'text-positive' : p.qty < 0 ? 'text-negative' : ''}`}>
                {p.qty}
              </td>
              <td className="py-1.5 px-2 font-mono tabular">{p.avg_price}</td>
              <td className="py-1.5 px-2 text-xs text-fg-muted whitespace-nowrap">{new Date(p.opened_at).toLocaleString()}</td>
              <td className="py-1.5 px-2 text-xs text-fg-muted whitespace-nowrap">{new Date(p.last_update_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FillsTable({ rows }: { rows: FillRow[] }) {
  if (rows.length === 0) return <p className="text-sm text-fg-muted">No fills yet.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-micro uppercase tracking-wider text-fg-subtle">
          <tr className="border-b border-border">
            {['When', 'Symbol', 'Kind', 'Qty', 'Price', 'Commission', 'P&L'].map((h) => (
              <th key={h} className="text-left py-2 px-2">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((f) => {
            const pnl = parseFloat(f.pnl);
            return (
              <tr key={f.id} className="border-b border-border/40 hover:bg-bg-surface/40">
                <td className="py-1.5 px-2 font-mono text-xs text-fg-muted whitespace-nowrap">
                  {new Date(f.at).toLocaleString()}
                </td>
                <td className="py-1.5 px-2 font-semibold">{f.symbol}</td>
                <td className="py-1.5 px-2 text-xs uppercase tracking-wider">{f.kind}</td>
                <td className="py-1.5 px-2 font-mono tabular">{f.qty}</td>
                <td className="py-1.5 px-2 font-mono tabular">{f.price}</td>
                <td className="py-1.5 px-2 font-mono tabular text-xs">{f.commission}</td>
                <td className={`py-1.5 px-2 font-mono tabular ${pnl > 0 ? 'text-positive' : pnl < 0 ? 'text-negative' : 'text-fg-muted'}`}>
                  {f.pnl}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function StatusPill({ status }: { status: string }) {
  const tone =
    status === 'filled' ? 'text-positive bg-positive/10 border-positive/30'
    : status === 'rejected' ? 'text-negative bg-negative/10 border-negative/30'
    : status === 'cancelled' ? 'text-fg-muted bg-bg-surface border-border'
    : 'text-accent bg-accent/10 border-accent/30';
  return (
    <span className={`inline-flex rounded-full border px-2 py-0.5 text-micro uppercase tracking-wider ${tone}`}>
      {status}
    </span>
  );
}

function LoadingRow() {
  return <p className="text-sm text-fg-muted">Loading…</p>;
}

function ErrorRow() {
  return <p className="text-sm text-negative">Failed to load — confirm you are logged in.</p>;
}
