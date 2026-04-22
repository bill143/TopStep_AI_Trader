'use client';

import { useState } from 'react';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';
import { apiFetch } from '@/lib/api';
import { useAuthStore } from '@/stores/auth-store';
import { useQueryClient } from '@tanstack/react-query';

interface Strategy {
  id: string;
  name: string;
  description: string;
  symbol: string;
  timeframe_minutes: number;
  direction_bias: 'long_only' | 'short_only' | 'both';
  max_contracts: number;
  stop_ticks: number;
  take_profit_ticks: number;
  enabled: boolean;
  tags: string[];
  created_at: string;
  updated_at: string;
}

interface StrategyForm {
  name: string;
  description: string;
  symbol: string;
  timeframe_minutes: number;
  direction_bias: 'long_only' | 'short_only' | 'both';
  max_contracts: number;
  stop_ticks: number;
  take_profit_ticks: number;
  enabled: boolean;
  tags: string[];
}

const defaultForm: StrategyForm = {
  name: '',
  description: '',
  symbol: 'ES',
  timeframe_minutes: 5,
  direction_bias: 'both',
  max_contracts: 2,
  stop_ticks: 20,
  take_profit_ticks: 40,
  enabled: true,
  tags: [],
};

export default function StrategiesPage() {
  const [showCreate, setShowCreate] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [form, setForm] = useState<StrategyForm>(defaultForm);
  const queryClient = useQueryClient();
  const token = useAuthStore((s) => s.accessToken);

  const strategiesQuery = useApiQuery<Strategy[]>(
    ['strategies'],
    '/api/strategies/',
  );

  const createMut = useApiMutation<Strategy, StrategyForm>('/api/strategies/');
  const deleteMut = { mutate: async (id: string) => {
    await apiFetch(`/api/strategies/${id}`, { method: 'DELETE', token: token ?? undefined });
    queryClient.invalidateQueries({ queryKey: ['strategies'] });
  }};

  function handleCreate() {
    createMut.mutate(form, {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: ['strategies'] });
        setShowCreate(false);
        setForm(defaultForm);
      },
    });
  }

  function handleEdit(s: Strategy) {
    setEditId(s.id);
    setForm({
      name: s.name,
      description: s.description,
      symbol: s.symbol,
      timeframe_minutes: s.timeframe_minutes,
      direction_bias: s.direction_bias,
      max_contracts: s.max_contracts,
      stop_ticks: s.stop_ticks,
      take_profit_ticks: s.take_profit_ticks,
      enabled: s.enabled,
      tags: s.tags,
    });
  }

  async function handleSaveEdit() {
    if (!editId) return;
    await apiFetch(`/api/strategies/${editId}`, {
      method: 'PATCH',
      body: JSON.stringify(form),
      token: token ?? undefined,
    });
    queryClient.invalidateQueries({ queryKey: ['strategies'] });
    setEditId(null);
    setForm(defaultForm);
  }

  return (
    <div className="p-6 space-y-6 max-w-7xl">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fg">Strategies</h1>
          <p className="text-sm text-fg-muted mt-1">
            Define and manage trading strategies with TopStep-compliant risk parameters.
          </p>
        </div>
        <button
          onClick={() => { setShowCreate(!showCreate); setEditId(null); setForm(defaultForm); }}
          className="rounded-md bg-accent text-bg-invert font-semibold px-4 py-2 text-sm hover:opacity-90"
        >
          {showCreate ? 'Cancel' : '+ New Strategy'}
        </button>
      </header>

      {/* Create / Edit form */}
      {(showCreate || editId) && (
        <section className="rounded-md border border-border bg-bg-elevated p-5">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">
            {editId ? 'Edit Strategy' : 'New Strategy'}
          </h2>
          <StrategyFormFields form={form} setForm={setForm} />
          <div className="flex gap-3 mt-4">
            <button
              onClick={editId ? handleSaveEdit : handleCreate}
              className="rounded-md bg-accent text-bg-invert font-semibold px-4 py-2 text-sm hover:opacity-90"
            >
              {editId ? 'Save' : 'Create'}
            </button>
            <button
              onClick={() => { setShowCreate(false); setEditId(null); setForm(defaultForm); }}
              className="rounded-md border border-border text-fg-muted px-4 py-2 text-sm hover:text-fg"
            >
              Cancel
            </button>
          </div>
        </section>
      )}

      {/* Strategy list */}
      <section className="rounded-md border border-border bg-bg-elevated p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">Your Strategies</h2>
        {strategiesQuery.isLoading && <p className="text-sm text-fg-muted">Loading...</p>}
        {strategiesQuery.isError && (
          <p className="text-sm text-negative">Failed to load strategies. Check auth.</p>
        )}
        {strategiesQuery.data && strategiesQuery.data.length === 0 && (
          <p className="text-sm text-fg-muted">No strategies yet. Create one above.</p>
        )}
        {strategiesQuery.data && strategiesQuery.data.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-micro uppercase tracking-wider text-fg-subtle">
                <tr className="border-b border-border">
                  <th className="text-left py-2 px-2">Name</th>
                  <th className="text-left py-2 px-2">Symbol</th>
                  <th className="text-left py-2 px-2">TF</th>
                  <th className="text-left py-2 px-2">Bias</th>
                  <th className="text-left py-2 px-2">Contracts</th>
                  <th className="text-left py-2 px-2">Stop</th>
                  <th className="text-left py-2 px-2">TP</th>
                  <th className="text-left py-2 px-2">Status</th>
                  <th className="text-left py-2 px-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {strategiesQuery.data.map((s) => (
                  <tr key={s.id} className="border-b border-border/50 hover:bg-bg-surface/40">
                    <td className="py-2 px-2 font-medium">{s.name}</td>
                    <td className="py-2 px-2 font-mono text-xs">{s.symbol}</td>
                    <td className="py-2 px-2 text-xs">{s.timeframe_minutes}m</td>
                    <td className="py-2 px-2 text-xs">{s.direction_bias}</td>
                    <td className="py-2 px-2 font-mono text-xs">{s.max_contracts}</td>
                    <td className="py-2 px-2 font-mono text-xs">{s.stop_ticks}t</td>
                    <td className="py-2 px-2 font-mono text-xs">{s.take_profit_ticks}t</td>
                    <td className="py-2 px-2">
                      <span className={`text-micro uppercase font-semibold ${s.enabled ? 'text-positive' : 'text-fg-muted'}`}>
                        {s.enabled ? 'Active' : 'Paused'}
                      </span>
                    </td>
                    <td className="py-2 px-2 flex gap-2">
                      <button onClick={() => handleEdit(s)} className="text-xs text-accent hover:underline">Edit</button>
                      <button onClick={() => deleteMut.mutate(s.id)} className="text-xs text-negative hover:underline">Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function StrategyFormFields({
  form, setForm,
}: { form: StrategyForm; setForm: (f: StrategyForm) => void }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <LabeledInput label="Name" value={form.name} onChange={(v) => setForm({ ...form, name: v })} />
      <LabeledInput label="Symbol" value={form.symbol} onChange={(v) => setForm({ ...form, symbol: v.toUpperCase() })} />
      <LabeledInput
        label="Timeframe (min)"
        value={String(form.timeframe_minutes)}
        onChange={(v) => setForm({ ...form, timeframe_minutes: Math.max(1, parseInt(v || '1')) })}
      />
      <LabeledSelect
        label="Direction bias"
        value={form.direction_bias}
        options={[
          { value: 'both', label: 'Both' },
          { value: 'long_only', label: 'Long Only' },
          { value: 'short_only', label: 'Short Only' },
        ]}
        onChange={(v) => setForm({ ...form, direction_bias: v as typeof form.direction_bias })}
      />
      <LabeledInput
        label="Max contracts"
        value={String(form.max_contracts)}
        onChange={(v) => setForm({ ...form, max_contracts: Math.max(1, parseInt(v || '1')) })}
      />
      <LabeledInput
        label="Stop ticks"
        value={String(form.stop_ticks)}
        onChange={(v) => setForm({ ...form, stop_ticks: Math.max(1, parseInt(v || '1')) })}
      />
      <LabeledInput
        label="TP ticks"
        value={String(form.take_profit_ticks)}
        onChange={(v) => setForm({ ...form, take_profit_ticks: Math.max(1, parseInt(v || '1')) })}
      />
      <div className="sm:col-span-2">
        <LabeledInput
          label="Description"
          value={form.description}
          onChange={(v) => setForm({ ...form, description: v })}
        />
      </div>
      <label className="flex items-center gap-2 mt-6">
        <input
          type="checkbox"
          checked={form.enabled}
          onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
          className="accent-accent"
        />
        <span className="text-sm text-fg">Enabled</span>
      </label>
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
