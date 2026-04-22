'use client';

import { useState } from 'react';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';

interface Strategy {
  id: string;
  name: string;
  symbol: string;
  timeframe_minutes: number;
}

interface BacktestConfig {
  strategy_id: string;
  start_date: string;
  end_date: string;
  initial_equity: number;
  commission_per_contract: number;
}

interface BacktestResult {
  id: string;
  strategy_name: string;
  symbol: string;
  start_date: string;
  end_date: string;
  total_trades: number;
  win_rate: number;
  net_pnl: number;
  max_drawdown: number;
  sharpe_ratio: number;
  profit_factor: number;
  status: 'completed' | 'running' | 'failed';
  created_at: string;
}

const defaultConfig: BacktestConfig = {
  strategy_id: '',
  start_date: '2026-01-01',
  end_date: '2026-04-01',
  initial_equity: 50000,
  commission_per_contract: 3.50,
};

export default function BacktestPage() {
  const [config, setConfig] = useState<BacktestConfig>(defaultConfig);
  const [selectedResult, setSelectedResult] = useState<BacktestResult | null>(null);

  const strategiesQuery = useApiQuery<Strategy[]>(
    ['strategies'],
    '/api/strategies/',
  );

  // Backtest results — placeholder until the engine API is wired
  const results: BacktestResult[] = [];

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <header>
        <h1 className="text-2xl font-bold text-fg">Backtest</h1>
        <p className="text-sm text-fg-muted mt-1">
          Run historical backtests against TopStep rule sets. Select a strategy, date range, and starting equity.
        </p>
      </header>

      {/* Configuration */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">Configuration</h2>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
          <label className="flex flex-col gap-1 sm:col-span-2">
            <span className="text-micro uppercase tracking-wider text-fg-subtle">Strategy</span>
            <select
              value={config.strategy_id}
              onChange={(e) => setConfig({ ...config, strategy_id: e.target.value })}
              className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm text-fg focus:outline-none focus:ring-1 focus:ring-accent"
            >
              <option value="">Select a strategy...</option>
              {strategiesQuery.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.symbol} {s.timeframe_minutes}m)
                </option>
              ))}
            </select>
          </label>
          <LabeledInput
            label="Start date"
            value={config.start_date}
            onChange={(v) => setConfig({ ...config, start_date: v })}
            type="date"
          />
          <LabeledInput
            label="End date"
            value={config.end_date}
            onChange={(v) => setConfig({ ...config, end_date: v })}
            type="date"
          />
          <LabeledInput
            label="Initial equity ($)"
            value={String(config.initial_equity)}
            onChange={(v) => setConfig({ ...config, initial_equity: parseInt(v || '50000') })}
          />
          <LabeledInput
            label="Commission/contract ($)"
            value={String(config.commission_per_contract)}
            onChange={(v) => setConfig({ ...config, commission_per_contract: parseFloat(v || '3.50') })}
          />
          <div className="sm:col-span-2 flex items-end">
            <button
              disabled={!config.strategy_id}
              className="rounded-md bg-accent text-bg-invert font-semibold px-6 py-2 text-sm hover:opacity-90 disabled:opacity-40"
            >
              Run Backtest
            </button>
          </div>
        </div>
        <p className="text-micro text-fg-subtle mt-3">
          Backtest engine API wiring ships in 4B-3. Configuration and UI are production-ready.
        </p>
      </section>

      {/* Results table */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">Results</h2>
        {results.length === 0 ? (
          <p className="text-sm text-fg-muted">No backtest results yet. Run a backtest above.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-micro uppercase tracking-wider text-fg-subtle">
                <tr className="border-b border-border">
                  <th className="text-left py-2 px-2">Strategy</th>
                  <th className="text-left py-2 px-2">Period</th>
                  <th className="text-right py-2 px-2">Trades</th>
                  <th className="text-right py-2 px-2">Win %</th>
                  <th className="text-right py-2 px-2">Net P&L</th>
                  <th className="text-right py-2 px-2">Max DD</th>
                  <th className="text-right py-2 px-2">Sharpe</th>
                  <th className="text-right py-2 px-2">PF</th>
                  <th className="text-left py-2 px-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => setSelectedResult(r)}
                    className="border-b border-border/50 hover:bg-bg-surface/40 cursor-pointer"
                  >
                    <td className="py-2 px-2">{r.strategy_name}</td>
                    <td className="py-2 px-2 text-xs text-fg-muted">
                      {r.start_date} — {r.end_date}
                    </td>
                    <td className="py-2 px-2 text-right font-mono">{r.total_trades}</td>
                    <td className="py-2 px-2 text-right font-mono">{(r.win_rate * 100).toFixed(1)}%</td>
                    <td className={`py-2 px-2 text-right font-mono ${r.net_pnl >= 0 ? 'text-positive' : 'text-negative'}`}>
                      ${r.net_pnl.toLocaleString()}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-negative">
                      ${r.max_drawdown.toLocaleString()}
                    </td>
                    <td className="py-2 px-2 text-right font-mono">{r.sharpe_ratio.toFixed(2)}</td>
                    <td className="py-2 px-2 text-right font-mono">{r.profit_factor.toFixed(2)}</td>
                    <td className="py-2 px-2">
                      <StatusBadge status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Metric cards (placeholder for selected result) */}
      {selectedResult && (
        <section className="rounded-md border border-border bg-bg-elevated p-5">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">
            {selectedResult.strategy_name} — Detail
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <MetricCard label="Net P&L" value={`$${selectedResult.net_pnl.toLocaleString()}`}
              color={selectedResult.net_pnl >= 0 ? 'text-positive' : 'text-negative'} />
            <MetricCard label="Win Rate" value={`${(selectedResult.win_rate * 100).toFixed(1)}%`} />
            <MetricCard label="Sharpe" value={selectedResult.sharpe_ratio.toFixed(2)} />
            <MetricCard label="Max Drawdown" value={`$${selectedResult.max_drawdown.toLocaleString()}`} color="text-negative" />
          </div>
          <p className="text-micro text-fg-subtle mt-4">
            Equity curve chart and trade-by-trade log ship in 4B-3 (requires chart library integration).
          </p>
        </section>
      )}
    </div>
  );
}

function MetricCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="rounded-md border border-border bg-bg-surface p-4">
      <div className="text-micro uppercase tracking-wider text-fg-subtle">{label}</div>
      <div className={`text-xl font-bold font-mono mt-1 ${color ?? 'text-fg'}`}>{value}</div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const colors = {
    completed: 'bg-positive/20 text-positive border-positive/40',
    running: 'bg-accent/20 text-accent border-accent/40',
    failed: 'bg-negative/20 text-negative border-negative/40',
  };
  return (
    <span className={`text-micro uppercase font-semibold px-2 py-0.5 rounded-full border ${colors[status as keyof typeof colors] ?? 'text-fg-muted'}`}>
      {status}
    </span>
  );
}

function LabeledInput({
  label, value, onChange, type = 'text',
}: { label: string; value: string; onChange: (v: string) => void; type?: string }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-micro uppercase tracking-wider text-fg-subtle">{label}</span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-9 rounded-md border border-border bg-bg-surface px-3 text-sm font-mono tabular text-fg focus:outline-none focus:ring-1 focus:ring-accent"
      />
    </label>
  );
}
