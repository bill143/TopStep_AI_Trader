'use client';

import { useState } from 'react';
import { Card, CardBody, CardHeader, CardTitle } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { useApiQuery, useApiMutation } from '@/lib/api-hooks';

interface KronosPrediction {
  horizon: string;
  direction: 'up' | 'down' | 'flat';
  probability_up: string;
  confidence: string;
  predicted_range: [string, string];
  predicted_close: string | null;
  model_version: string;
  generated_at: string | null;
}

interface ForecastResponse {
  symbol: string;
  timeframe: string;
  predictions: KronosPrediction[];
}

interface MetricsRow {
  symbol: string;
  timeframe: string;
  horizon: string;
  total_predictions: number;
  correct_predictions: number;
  accuracy: string;
  last_evaluated_at: string | null;
}

const SYMBOLS = ['NQ', 'MNQ', 'ES', 'MES'] as const;
const HORIZONS = ['15m', '1h', '4h'] as const;

const DIRECTION_STYLES = {
  up: { label: 'Bullish', color: 'text-positive', bg: 'bg-positive/10', border: 'border-positive/30' },
  down: { label: 'Bearish', color: 'text-negative', bg: 'bg-negative/10', border: 'border-negative/30' },
  flat: { label: 'Neutral', color: 'text-fg-muted', bg: 'bg-bg-surface/50', border: 'border-border' },
} as const;

export default function MlPage() {
  const [selectedHorizon, setSelectedHorizon] = useState<string>('1h');
  const [selectedSymbol, setSelectedSymbol] = useState<string>('NQ');

  const metricsQuery = useApiQuery<MetricsRow[]>(
    ['kronos', 'metrics'],
    '/api/ml/kronos/metrics',
    { refetchInterval: 60_000, retry: 1 },
  );

  const forecastMutation = useApiMutation<ForecastResponse, {
    symbol: string;
    timeframe: string;
    horizons: string[];
  }>('/api/ml/kronos/forecast');

  const runForecast = () => {
    forecastMutation.mutate({
      symbol: selectedSymbol,
      timeframe: '15m',
      horizons: [...HORIZONS],
    });
  };

  return (
    <div className="flex flex-col gap-6 p-6 max-w-7xl mx-auto">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fg">ML Models</h1>
          <p className="text-sm text-fg-muted">
            Kronos K-line forecasting, accuracy tracking, and model management.
          </p>
        </div>
      </header>

      {/* Kronos Forecast Section */}
      <section>
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Kronos Forecast</CardTitle>
              <div className="flex items-center gap-2">
                <select
                  value={selectedSymbol}
                  onChange={(e) => setSelectedSymbol(e.target.value)}
                  className="text-xs bg-bg-surface border border-border rounded px-2 py-1 text-fg"
                >
                  {SYMBOLS.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                <div className="flex rounded-md border border-border overflow-hidden">
                  {HORIZONS.map((h) => (
                    <button
                      key={h}
                      onClick={() => setSelectedHorizon(h)}
                      className={`px-3 py-1 text-xs font-medium transition-colors ${
                        selectedHorizon === h
                          ? 'bg-accent text-accent-fg'
                          : 'bg-bg-surface text-fg-muted hover:text-fg'
                      }`}
                    >
                      {h}
                    </button>
                  ))}
                </div>
                <Button
                  size="sm"
                  onClick={runForecast}
                  disabled={forecastMutation.isPending}
                >
                  {forecastMutation.isPending ? 'Running...' : 'Run Forecast'}
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardBody>
            {forecastMutation.data ? (
              <ForecastTable
                predictions={forecastMutation.data.predictions}
                selectedHorizon={selectedHorizon}
              />
            ) : forecastMutation.isError ? (
              <div className="text-sm text-negative p-4 rounded-md bg-negative/10 border border-negative/30">
                Forecast failed. The Kronos model may not be loaded, or no bar data is available.
              </div>
            ) : (
              <div className="text-sm text-fg-muted text-center py-8">
                Select a symbol and click &quot;Run Forecast&quot; to generate Kronos predictions.
              </div>
            )}
          </CardBody>
        </Card>
      </section>

      {/* Accuracy Metrics Section */}
      <section>
        <Card>
          <CardHeader>
            <CardTitle>Accuracy Metrics (last 30 days)</CardTitle>
          </CardHeader>
          <CardBody>
            {metricsQuery.data && metricsQuery.data.length > 0 ? (
              <MetricsTable metrics={metricsQuery.data} />
            ) : metricsQuery.isError ? (
              <div className="text-sm text-fg-muted">
                Unable to load accuracy metrics.
              </div>
            ) : (
              <div className="text-sm text-fg-muted text-center py-8">
                No evaluated predictions yet. Accuracy metrics will appear after forecasts are
                compared against actual outcomes.
              </div>
            )}
          </CardBody>
        </Card>
      </section>
    </div>
  );
}

function ForecastTable({
  predictions,
  selectedHorizon,
}: {
  predictions: KronosPrediction[];
  selectedHorizon: string;
}) {
  const filtered = predictions.filter(
    (p) => p.horizon === selectedHorizon || selectedHorizon === 'all',
  );

  if (filtered.length === 0) {
    return (
      <div className="text-sm text-fg-muted text-center py-4">
        No predictions for horizon {selectedHorizon}.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-fg-muted text-xs uppercase tracking-wider">
            <th className="text-left py-2 px-3">Horizon</th>
            <th className="text-left py-2 px-3">Direction</th>
            <th className="text-right py-2 px-3">Prob Up</th>
            <th className="text-right py-2 px-3">Confidence</th>
            <th className="text-right py-2 px-3">Range</th>
            <th className="text-right py-2 px-3">Pred Close</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((pred) => {
            const style = DIRECTION_STYLES[pred.direction];
            return (
              <tr
                key={pred.horizon}
                className={`border-b border-border/50 ${style.bg}`}
              >
                <td className="py-2 px-3 font-mono">{pred.horizon}</td>
                <td className={`py-2 px-3 font-semibold ${style.color}`}>
                  {style.label}
                </td>
                <td className="py-2 px-3 text-right font-mono">
                  {(parseFloat(pred.probability_up) * 100).toFixed(1)}%
                </td>
                <td className="py-2 px-3 text-right font-mono">
                  {(parseFloat(pred.confidence) * 100).toFixed(1)}%
                </td>
                <td className="py-2 px-3 text-right font-mono">
                  {pred.predicted_range[0]} – {pred.predicted_range[1]}
                </td>
                <td className="py-2 px-3 text-right font-mono">
                  {pred.predicted_close ?? '--'}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function MetricsTable({ metrics }: { metrics: MetricsRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-fg-muted text-xs uppercase tracking-wider">
            <th className="text-left py-2 px-3">Symbol</th>
            <th className="text-left py-2 px-3">Timeframe</th>
            <th className="text-left py-2 px-3">Horizon</th>
            <th className="text-right py-2 px-3">Total</th>
            <th className="text-right py-2 px-3">Correct</th>
            <th className="text-right py-2 px-3">Accuracy</th>
            <th className="text-right py-2 px-3">Last Evaluated</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((m) => {
            const acc = parseFloat(m.accuracy) * 100;
            const accColor =
              acc >= 60 ? 'text-positive' : acc >= 45 ? 'text-fg' : 'text-negative';
            return (
              <tr
                key={`${m.symbol}-${m.timeframe}-${m.horizon}`}
                className="border-b border-border/50"
              >
                <td className="py-2 px-3 font-mono">{m.symbol}</td>
                <td className="py-2 px-3 font-mono">{m.timeframe}</td>
                <td className="py-2 px-3 font-mono">{m.horizon}</td>
                <td className="py-2 px-3 text-right font-mono">{m.total_predictions}</td>
                <td className="py-2 px-3 text-right font-mono">{m.correct_predictions}</td>
                <td className={`py-2 px-3 text-right font-mono font-semibold ${accColor}`}>
                  {acc.toFixed(1)}%
                </td>
                <td className="py-2 px-3 text-right text-fg-muted text-xs">
                  {m.last_evaluated_at
                    ? new Date(m.last_evaluated_at).toLocaleString()
                    : '--'}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
