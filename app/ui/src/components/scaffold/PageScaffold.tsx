import type { ReactNode } from 'react';
import { StepFourBadge } from './StepFourBadge';

interface PageScaffoldProps {
  title: string;
  description: string;
  children?: ReactNode;
}

export function PageScaffold({ title, description, children }: PageScaffoldProps) {
  return (
    <div className="flex flex-col gap-6 p-6 max-w-7xl mx-auto">
      <header className="flex flex-col gap-2">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold text-fg">{title}</h1>
          <StepFourBadge />
        </div>
        <p className="text-sm text-fg-muted max-w-2xl">{description}</p>
      </header>
      <div className="flex-1 rounded-lg border border-border bg-bg-elevated/50 min-h-[200px] flex items-center justify-center">
        {children ?? (
          <p className="text-fg-subtle text-sm">This module is under active development.</p>
        )}
      </div>
    </div>
  );
}
