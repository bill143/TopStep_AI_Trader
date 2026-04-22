'use client';

import { useEffect, useState } from 'react';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';
import { apiFetch } from '@/lib/api';
import { useAuthStore } from '@/stores/auth-store';
import { useQueryClient } from '@tanstack/react-query';

interface NotificationPrefs {
  email_enabled: boolean;
  email_address: string | null;
  telegram_enabled: boolean;
  telegram_bot_token: string | null;
  telegram_chat_id: string | null;
  discord_enabled: boolean;
  discord_webhook_url: string | null;
  push_enabled: boolean;
  sendgrid_api_key: string | null;
}

interface BrokerCredentials {
  tradovate_username: string | null;
  tradovate_password: string | null;
  tradovate_app_id: string | null;
  tradovate_app_version: string | null;
  tradovate_cid: string | null;
  tradovate_sec: string | null;
  rithmic_username: string | null;
  rithmic_password: string | null;
  rithmic_server_url: string | null;
  ninjatrader_path: string | null;
}

interface UserSettings {
  theme: 'dark' | 'light' | 'system';
  default_symbol: string;
  default_contracts: number;
  timezone: string;
  notifications: NotificationPrefs;
  broker_credentials: BrokerCredentials;
}

interface SettingsResponse {
  user_id: string;
  settings: UserSettings;
  updated_at: string;
}

const defaultSettings: UserSettings = {
  theme: 'dark',
  default_symbol: 'ES',
  default_contracts: 1,
  timezone: 'America/Chicago',
  notifications: {
    email_enabled: false,
    email_address: null,
    telegram_enabled: false,
    telegram_bot_token: null,
    telegram_chat_id: null,
    discord_enabled: false,
    discord_webhook_url: null,
    push_enabled: false,
    sendgrid_api_key: null,
  },
  broker_credentials: {
    tradovate_username: null,
    tradovate_password: null,
    tradovate_app_id: null,
    tradovate_app_version: null,
    tradovate_cid: null,
    tradovate_sec: null,
    rithmic_username: null,
    rithmic_password: null,
    rithmic_server_url: null,
    ninjatrader_path: null,
  },
};

export default function SettingsPage() {
  const [form, setForm] = useState<UserSettings>(defaultSettings);
  const [saved, setSaved] = useState(false);
  const token = useAuthStore((s) => s.accessToken);
  const queryClient = useQueryClient();

  const settingsQuery = useApiQuery<SettingsResponse>(
    ['settings'],
    '/api/settings/',
  );

  useEffect(() => {
    if (settingsQuery.data) {
      setForm(settingsQuery.data.settings);
    }
  }, [settingsQuery.data]);

  async function handleSave() {
    await apiFetch('/api/settings/', {
      method: 'PUT',
      body: JSON.stringify(form),
      token: token ?? undefined,
    });
    queryClient.invalidateQueries({ queryKey: ['settings'] });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  return (
    <div className="p-6 space-y-6 max-w-4xl">
      <header>
        <h1 className="text-2xl font-bold text-fg">Settings</h1>
        <p className="text-sm text-fg-muted mt-1">
          Platform configuration, notification preferences, and broker credentials.
        </p>
      </header>

      {/* General */}
      <Section title="General">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <LabeledSelect
            label="Theme"
            value={form.theme}
            options={[
              { value: 'dark', label: 'Dark' },
              { value: 'light', label: 'Light' },
              { value: 'system', label: 'System' },
            ]}
            onChange={(v) => setForm({ ...form, theme: v as UserSettings['theme'] })}
          />
          <LabeledInput
            label="Default symbol"
            value={form.default_symbol}
            onChange={(v) => setForm({ ...form, default_symbol: v.toUpperCase() })}
          />
          <LabeledInput
            label="Default contracts"
            value={String(form.default_contracts)}
            onChange={(v) => setForm({ ...form, default_contracts: Math.max(1, parseInt(v || '1')) })}
          />
          <LabeledSelect
            label="Timezone"
            value={form.timezone}
            options={[
              { value: 'America/Chicago', label: 'Chicago (CT)' },
              { value: 'America/New_York', label: 'New York (ET)' },
              { value: 'America/Los_Angeles', label: 'Los Angeles (PT)' },
              { value: 'UTC', label: 'UTC' },
            ]}
            onChange={(v) => setForm({ ...form, timezone: v })}
          />
        </div>
      </Section>

      {/* Notifications */}
      <Section title="Notifications">
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <ToggleRow label="Email alerts" checked={form.notifications.email_enabled}
              onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, email_enabled: v } })} />
            {form.notifications.email_enabled && (
              <LabeledInput label="Email address" value={form.notifications.email_address ?? ''}
                onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, email_address: v } })} />
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <ToggleRow label="Telegram alerts" checked={form.notifications.telegram_enabled}
              onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, telegram_enabled: v } })} />
            {form.notifications.telegram_enabled && (
              <>
                <LabeledInput label="Bot token" value={form.notifications.telegram_bot_token ?? ''}
                  onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, telegram_bot_token: v } })}
                  type="password" />
                <LabeledInput label="Chat ID" value={form.notifications.telegram_chat_id ?? ''}
                  onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, telegram_chat_id: v } })} />
              </>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <ToggleRow label="Discord alerts" checked={form.notifications.discord_enabled}
              onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, discord_enabled: v } })} />
            {form.notifications.discord_enabled && (
              <LabeledInput label="Webhook URL" value={form.notifications.discord_webhook_url ?? ''}
                onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, discord_webhook_url: v } })}
                type="password" />
            )}
          </div>
          <ToggleRow label="Browser push notifications" checked={form.notifications.push_enabled}
            onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, push_enabled: v } })} />
          <LabeledInput label="SendGrid API key" value={form.notifications.sendgrid_api_key ?? ''}
            onChange={(v) => setForm({ ...form, notifications: { ...form.notifications, sendgrid_api_key: v } })}
            type="password" />
        </div>
      </Section>

      {/* Broker credentials */}
      <Section title="Broker Credentials">
        <p className="text-xs text-fg-subtle mb-4">
          Credentials are encrypted at rest with AES-256-GCM. Adapters are PAPER-only in this release; live wiring ships in 4B-3.
        </p>

        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-muted mt-4 mb-2">Tradovate</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <LabeledInput label="Username" value={form.broker_credentials.tradovate_username ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_username: v } })} />
          <LabeledInput label="Password" value={form.broker_credentials.tradovate_password ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_password: v } })}
            type="password" />
          <LabeledInput label="App ID" value={form.broker_credentials.tradovate_app_id ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_app_id: v } })} />
          <LabeledInput label="App Version" value={form.broker_credentials.tradovate_app_version ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_app_version: v } })} />
          <LabeledInput label="CID" value={form.broker_credentials.tradovate_cid ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_cid: v } })}
            type="password" />
          <LabeledInput label="Secret" value={form.broker_credentials.tradovate_sec ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, tradovate_sec: v } })}
            type="password" />
        </div>

        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-muted mt-6 mb-2">Rithmic</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <LabeledInput label="Username" value={form.broker_credentials.rithmic_username ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, rithmic_username: v } })} />
          <LabeledInput label="Password" value={form.broker_credentials.rithmic_password ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, rithmic_password: v } })}
            type="password" />
          <LabeledInput label="Server URL" value={form.broker_credentials.rithmic_server_url ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, rithmic_server_url: v } })} />
        </div>

        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-muted mt-6 mb-2">NinjaTrader (observe only)</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <LabeledInput label="NT install path" value={form.broker_credentials.ninjatrader_path ?? ''}
            onChange={(v) => setForm({ ...form, broker_credentials: { ...form.broker_credentials, ninjatrader_path: v } })} />
        </div>
      </Section>

      {/* Save button */}
      <div className="flex items-center gap-3">
        <button
          onClick={handleSave}
          className="rounded-md bg-accent text-bg-invert font-semibold px-6 py-2 text-sm hover:opacity-90"
        >
          Save Settings
        </button>
        {saved && <span className="text-sm text-positive">Saved</span>}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-md border border-border bg-bg-elevated p-5">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-fg mb-4">{title}</h2>
      {children}
    </section>
  );
}

function ToggleRow({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-3 cursor-pointer">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="accent-accent" />
      <span className="text-sm text-fg">{label}</span>
    </label>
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
