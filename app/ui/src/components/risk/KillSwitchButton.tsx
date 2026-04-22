'use client';

import { useState } from 'react';
import { AlertOctagon, X } from 'lucide-react';
import { Button } from '@/components/ui/Button';

interface KillSwitchButtonProps {
  onTrip: (reason: string) => Promise<void>;
  disabled?: boolean;
}

export function KillSwitchButton({ onTrip, disabled }: KillSwitchButtonProps) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [pending, setPending] = useState(false);

  const handleConfirm = async () => {
    if (!reason.trim()) return;
    setPending(true);
    try {
      await onTrip(reason.trim());
      setOpen(false);
      setReason('');
    } finally {
      setPending(false);
    }
  };

  return (
    <>
      <Button
        variant="danger"
        size="md"
        onClick={() => setOpen(true)}
        disabled={disabled}
        className="gap-2"
      >
        <AlertOctagon size={16} />
        Kill Switch
      </Button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-labelledby="kill-switch-title"
        >
          <div className="card w-full max-w-md p-6 animate-fade-in">
            <div className="flex items-start justify-between mb-4">
              <div className="flex items-start gap-3">
                <AlertOctagon className="text-negative shrink-0" size={24} />
                <div>
                  <h2 id="kill-switch-title" className="text-lg font-semibold text-fg">
                    Trip Kill Switch
                  </h2>
                  <p className="text-sm text-fg-muted mt-1">
                    Cancel every working order. Flatten every position. Block new orders
                    until admin+MFA re-arm. This action is logged.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setOpen(false)}
                className="text-fg-subtle hover:text-fg"
                aria-label="Close"
              >
                <X size={20} />
              </button>
            </div>
            <label className="block text-xs font-semibold text-fg-muted uppercase tracking-wider mb-1">
              Reason (required, audited)
            </label>
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. data feed gone stale"
              className="w-full bg-bg border border-border-strong rounded-md px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus-visible:border-accent"
              autoFocus
            />
            <div className="flex items-center justify-end gap-3 mt-6">
              <Button variant="ghost" onClick={() => setOpen(false)} disabled={pending}>
                Cancel
              </Button>
              <Button
                variant="danger"
                onClick={handleConfirm}
                disabled={!reason.trim() || pending}
              >
                {pending ? 'Tripping…' : 'Confirm trip'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
