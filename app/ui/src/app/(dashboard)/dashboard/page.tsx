'use client';

import { Card, CardBody, CardHeader, CardTitle } from '@/components/ui/Card';
import { TopStepRuleGauge } from '@/components/risk/TopStepRuleGauge';
import { KillSwitchButton } from '@/components/risk/KillSwitchButton';
import { AgentFeed } from '@/components/agents/AgentFeed';
import { KronosForecastCard } from '@/components/ml/KronosForecastCard';
import { useApiQuery } from '@/lib/api-hooks';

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

export default function DashboardPage() {
  const snapshotQuery = useApiQuery<RiskSnapshot>(
    ['risk', 'snapshot'],
    '/api/risk/snapshot',
    { refetchInterval: 5_000 },
  );

  return (
    <div className="flex flex-col gap-6 p-6 max-w-7xl mx-auto">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fg">Dashboard</h1>
          <p className="text-sm text-fg-muted">
            {snapshotQuery.data
              ? `${snapshotQuery.data.broker_binding} · ${snapshotQuery.data.phase} phase`
              : 'Loading account…'}
          </p>
        </div>
        <KillSwitchButton
          onTrip={async () => {
            /* Real trip lives on /risk (needs reason + MFA). This button is a visual affordance only. */
          }}
        />
      </header>

      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {snapshotQuery.data ? (
          <GaugeCards snapshot={snapshotQuery.data} />
        ) : snapshotQuery.isError ? (
          <ErrorBanner label="risk snapshot" />
        ) : (
          <LoadingSkeleton count={3} />
        )}
      </section>

      <KronosForecastCard symbol="NQ" />

      <Card>
        <CardHeader>
          <CardTitle>Agent Feed</CardTitle>
        </CardHeader>
        <CardBody className="p-0">
          {/* Per-node graph thoughts endpoint TBD — /api/agents/runs returns decision summaries only. */}
          <AgentFeed thoughts={[]} />
          <p className="px-4 py-3 text-xs text-fg-muted border-t border-border">
            Live per-node feed lands in Step 4B-2. For now, see /agents for the last decision + rationale.
          </p>
        </CardBody>
      </Card>
    </div>
  );
}

function GaugeCards({ snapshot }: { snapshot: RiskSnapshot }) {
  const equity = parseFloat(snapshot.current_equity);
  const tddFloor = equity - parseFloat(snapshot.tdd_headroom);
  const mllFloor = equity - parseFloat(snapshot.mll_headroom);
  const consistencyLimitPct = parseFloat(snapshot.consistency_limit_pct);
  const dailyPnlSharePct =
    equity > 0 ? (Math.abs(parseFloat(snapshot.daily_pnl)) / equity) * 100 : 0;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Trailing Drawdown</CardTitle>
        </CardHeader>
        <CardBody>
          <TopStepRuleGauge label="TDD" value={equity} floor={tddFloor} unit="$" />
        </CardBody>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Max Loss Limit</CardTitle>
        </CardHeader>
        <CardBody>
          <TopStepRuleGauge label="MLL" value={equity} floor={mllFloor} unit="$" />
        </CardBody>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Consistency</CardTitle>
        </CardHeader>
        <CardBody>
          <TopStepRuleGauge
            label="Max-day share"
            value={consistencyLimitPct}
            floor={dailyPnlSharePct}
            unit="%"
            warningThreshold={0.4}
          />
        </CardBody>
      </Card>
    </>
  );
}

function LoadingSkeleton({ count }: { count: number }) {
  return (
    <>
      {Array.from({ length: count }).map((_, i) => (
        <Card key={i}>
          <CardHeader>
            <CardTitle>Loading…</CardTitle>
          </CardHeader>
          <CardBody>
            <div className="h-24 animate-pulse bg-bg-surface/40 rounded-md" />
          </CardBody>
        </Card>
      ))}
    </>
  );
}

function ErrorBanner({ label }: { label: string }) {
  return (
    <div className="md:col-span-3 rounded-md border border-negative/40 bg-negative/10 p-5 text-sm text-negative">
      Failed to load {label}. Confirm you are logged in and the API is reachable.
    </div>
  );
}
