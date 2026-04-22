'use client';

import { cn } from '@/lib/cn';

interface TopStepRuleGaugeProps {
  label: string;
  value: number;        // current (e.g. 47_225)
  floor: number;        // threshold (e.g. 47_000)
  unit?: string;        // "$" | "%"
  warningThreshold?: number; // 0..1 fraction of limit to trigger warning colour
  className?: string;
}

export function TopStepRuleGauge({
  label,
  value,
  floor,
  unit = '$',
  warningThreshold = 0.2,
  className,
}: TopStepRuleGaugeProps) {
  const headroom = value - floor;
  const pctHeadroom = floor > 0 ? Math.max(0, headroom / floor) : 0;
  const normalised = Math.min(1, pctHeadroom / warningThreshold);

  const state =
    headroom <= 0
      ? 'breached'
      : pctHeadroom < warningThreshold * 0.5
        ? 'critical'
        : pctHeadroom < warningThreshold
          ? 'warn'
          : 'ok';

  const colour =
    state === 'breached'
      ? 'text-negative'
      : state === 'critical'
        ? 'text-negative'
        : state === 'warn'
          ? 'text-warning'
          : 'text-positive';

  const trackColour =
    state === 'breached' || state === 'critical'
      ? 'stroke-negative'
      : state === 'warn'
        ? 'stroke-warning'
        : 'stroke-positive';

  const radius = 56;
  const circ = 2 * Math.PI * radius;
  const dashOffset = circ * (1 - normalised);

  return (
    <div className={cn('flex flex-col items-center gap-2', className)}>
      <div className="relative w-32 h-32">
        <svg viewBox="0 0 128 128" className="w-full h-full -rotate-90">
          <circle cx="64" cy="64" r={radius} className="stroke-border" strokeWidth="8" fill="none" />
          <circle
            cx="64"
            cy="64"
            r={radius}
            className={cn(trackColour, 'transition-[stroke-dashoffset] duration-300 ease-out')}
            strokeWidth="8"
            fill="none"
            strokeDasharray={circ}
            strokeDashoffset={dashOffset}
            strokeLinecap="round"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <div className={cn('text-xl font-mono font-semibold tabular', colour)}>
            {unit === '$' ? '$' : ''}
            {Math.round(headroom).toLocaleString('en-US')}
            {unit === '%' ? '%' : ''}
          </div>
          <div className="text-micro uppercase tracking-wider text-fg-subtle mt-0.5">
            headroom
          </div>
        </div>
      </div>
      <div className="flex flex-col items-center gap-0.5">
        <div className="text-xs font-semibold text-fg uppercase tracking-wider">{label}</div>
        <div className="text-micro text-fg-muted font-mono tabular">
          floor {unit === '$' ? '$' : ''}
          {Math.round(floor).toLocaleString('en-US')}
          {unit === '%' ? '%' : ''} · now {unit === '$' ? '$' : ''}
          {Math.round(value).toLocaleString('en-US')}
          {unit === '%' ? '%' : ''}
        </div>
      </div>
    </div>
  );
}
