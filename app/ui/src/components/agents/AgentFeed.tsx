'use client';

import { cn } from '@/lib/cn';

export interface AgentThought {
  id: string;
  role:
    | 'market_analyst'
    | 'fundamentals_analyst'
    | 'news_analyst'
    | 'sentiment_analyst'
    | 'bull_researcher'
    | 'bear_researcher'
    | 'research_manager'
    | 'trader'
    | 'aggressive_debator'
    | 'conservative_debator'
    | 'neutral_debator'
    | 'portfolio_manager';
  content: string;
  timestamp: string; // ISO
}

const roleColour: Record<AgentThought['role'], string> = {
  market_analyst: 'text-info',
  fundamentals_analyst: 'text-info',
  news_analyst: 'text-info',
  sentiment_analyst: 'text-info',
  bull_researcher: 'text-positive',
  bear_researcher: 'text-negative',
  research_manager: 'text-warning',
  trader: 'text-accent',
  aggressive_debator: 'text-negative',
  conservative_debator: 'text-positive',
  neutral_debator: 'text-fg-muted',
  portfolio_manager: 'text-warning',
};

const roleLabel: Record<AgentThought['role'], string> = {
  market_analyst: 'MARKET',
  fundamentals_analyst: 'FUND',
  news_analyst: 'NEWS',
  sentiment_analyst: 'SENT',
  bull_researcher: 'BULL',
  bear_researcher: 'BEAR',
  research_manager: 'RMGR',
  trader: 'TRADER',
  aggressive_debator: 'AGG',
  conservative_debator: 'CONS',
  neutral_debator: 'NEUT',
  portfolio_manager: 'PM',
};

export function AgentFeed({ thoughts }: { thoughts: AgentThought[] }) {
  if (thoughts.length === 0) {
    return (
      <div className="p-8 text-center text-sm text-fg-subtle">
        Waiting for agent activity…
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2 font-mono text-sm">
      {thoughts.map((t) => (
        <div
          key={t.id}
          className="flex items-start gap-3 px-4 py-2 border-l-2 border-border-strong hover:bg-bg-surface/30 animate-fade-in"
        >
          <span className={cn('w-14 shrink-0 font-semibold text-xs', roleColour[t.role])}>
            {roleLabel[t.role]}
          </span>
          <span className="text-micro text-fg-subtle tabular shrink-0">
            {new Date(t.timestamp).toLocaleTimeString('en-US', {
              hour12: false,
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
            })}
          </span>
          <p className="text-fg flex-1 leading-relaxed">{t.content}</p>
        </div>
      ))}
    </div>
  );
}
