'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Card, CardBody, CardHeader, CardTitle } from '@/components/ui/Card';
import { useApiMutation } from '@/lib/api-hooks';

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

interface ForecastRequest {
  symbol: string;
  timeframe: string;
  horizons: string[];
}

const DIRECTION_STYLES = {
  up: { label: 'Bullish', color: 'text-positive', bg: 'bg-positive/10' },
  down: { label: 'Bearish', color: 'text-negative', bg: 'bg-negative/10' },
  flat: { label: 'Neutral', color: 'text-fg-muted', bg: 'bg-bg-surface/50' },
} as const;

const HORIZONS = ['15m', '1h', '4h'];
const REFETCH_INTERVAL = 30_000;

export function KronosForecastCard({ symbol = 'NQ' }: { symbol?: string }) {
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [error, setError] = useState<boolean>(false);
  const mutation = useApiMutation<ForecastResponse, ForecastRequest>(
    '/api/ml/kronos/forecast',
  );

  const fetchForecast = useCallback(() => {
    mutation.mutate(
      { symbol, timeframe: '15m', horizons: HORIZONS },
      {
        onSuccess: (resp) => { setData(resp); setError(false); },
        onError: () => { setError(true); },
      },
    );
  }, [symbol]);

  useEffect(() => {
    fetchForecast();
    const id = setInterval(fetchForecast, REFETCH_INTERVAL);
    return () => clearInterval(id);
  }, [fetchForecast]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Kronos Forecast</CardTitle>
      </CardHeader>
      <CardBody>
        {data ? (
          <ForecastGrid predictions={data.predictions} />
        ) : error ? (
          <div className="text-sm text-fg-muted">
            Kronos forecast unavailable. The model may still be loading.
          </div>
        ) : (
          <ForecastPlaceholder />
        )}
      </CardBody>
    </Card>
  );
}

function ForecastGrid({ predictions }: { predictions: KronosPrediction[] }) {
  if (predictions.length === 0) {
    return <ForecastPlaceholder />;
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {predictions.map((pred) => {
        const style = DIRECTION_STYLES[pred.direction];
        const confidence = parseFloat(pred.confidence) * 100;
        const probUp = parseFloat(pred.probability_up) * 100;

        return (
          <div
            key={pred.horizon}
            className={`rounded-md border border-border p-3 ${style.bg}`}
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-fg-muted uppercase tracking-wider">
                {pred.horizon}
              </span>
              <span className={`text-xs font-bold ${style.color}`}>
                {style.label}
              </span>
            </div>
            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-fg-muted">Prob up</span>
                <span className="text-fg font-mono">{probUp.toFixed(1)}%</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-fg-muted">Confidence</span>
                <span className="text-fg font-mono">{confidence.toFixed(1)}%</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-fg-muted">Range</span>
                <span className="text-fg font-mono">
                  {pred.predicted_range[0]} – {pred.predicted_range[1]}
                </span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ForecastPlaceholder() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {HORIZONS.map((h) => (
        <div
          key={h}
          className="rounded-md border border-border p-3 bg-bg-surface/30"
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-fg-muted uppercase tracking-wider">
              {h}
            </span>
            <span className="text-xs text-fg-subtle">--</span>
          </div>
          <div className="h-12 animate-pulse bg-bg-surface/40 rounded-md" />
        </div>
      ))}
    </div>
  );
}
