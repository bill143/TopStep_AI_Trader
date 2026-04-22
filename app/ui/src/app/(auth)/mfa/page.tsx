'use client';

import { useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { useAuthStore } from '@/stores/auth-store';

type Step = 'start' | 'scan' | 'verify' | 'backup' | 'done';

interface MfaEnrollment {
  secret_base32: string;
  otpauth_uri: string;
}

interface BackupCodes {
  codes: string[];
}

export default function MfaPage() {
  const [step, setStep] = useState<Step>('start');
  const [enrollment, setEnrollment] = useState<MfaEnrollment | null>(null);
  const [code, setCode] = useState('');
  const [backupCodes, setBackupCodes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const token = useAuthStore((s) => s.accessToken);

  async function handleEnroll() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<MfaEnrollment>('/auth/mfa/enroll', {
        method: 'POST',
        token: token ?? undefined,
      });
      setEnrollment(data);
      setStep('scan');
    } catch (e: any) {
      setError(e?.message || 'Enrollment failed');
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify() {
    if (code.length !== 6 || !/^\d{6}$/.test(code)) {
      setError('Enter a 6-digit code');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await apiFetch('/auth/mfa/activate?code=' + code, {
        method: 'POST',
        token: token ?? undefined,
      });
      setStep('backup');
    } catch (e: any) {
      setError(e?.message || 'Invalid code');
    } finally {
      setLoading(false);
    }
  }

  async function handleGenerateBackupCodes() {
    if (code.length !== 6) {
      setError('Enter your current TOTP code to generate backup codes');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<BackupCodes>('/auth/mfa/backup-codes?code=' + code, {
        method: 'POST',
        token: token ?? undefined,
      });
      setBackupCodes(data.codes);
      setStep('done');
    } catch (e: any) {
      setError(e?.message || 'Failed to generate backup codes');
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center px-4 bg-bg">
      <div className="w-full max-w-md space-y-6">
        <header className="text-center">
          <h1 className="text-2xl font-bold text-fg">Multi-Factor Authentication</h1>
          <p className="text-sm text-fg-muted mt-1">Secure your account with TOTP</p>
        </header>

        {error && (
          <div className="rounded-md border border-negative/40 bg-negative/10 p-3 text-sm text-negative">
            {error}
          </div>
        )}

        {/* Step 1: Start enrollment */}
        {step === 'start' && (
          <div className="rounded-md border border-border bg-bg-elevated p-6 space-y-4">
            <p className="text-sm text-fg">
              MFA adds an extra layer of security. You will need an authenticator app
              (Google Authenticator, Authy, 1Password, etc.) to scan a QR code.
            </p>
            <p className="text-xs text-fg-muted">
              Admin accounts require MFA to access live mode, Settings, and kill switch operations.
            </p>
            <button
              onClick={handleEnroll}
              disabled={loading}
              className="w-full rounded-md bg-accent text-bg-invert font-semibold px-4 py-2.5 text-sm hover:opacity-90 disabled:opacity-40"
            >
              {loading ? 'Setting up...' : 'Begin Setup'}
            </button>
          </div>
        )}

        {/* Step 2: Scan QR code */}
        {step === 'scan' && enrollment && (
          <div className="rounded-md border border-border bg-bg-elevated p-6 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Scan QR Code</h2>
            <p className="text-xs text-fg-muted">
              Open your authenticator app and scan this code. If you cannot scan, manually enter the secret below.
            </p>
            <div className="flex justify-center py-4">
              <div className="bg-white p-3 rounded-lg">
                <QRCodeSVG value={enrollment.otpauth_uri} size={200} level="M" />
              </div>
            </div>
            <div className="rounded-md bg-bg-surface p-3">
              <div className="text-micro uppercase tracking-wider text-fg-subtle mb-1">Manual entry key</div>
              <code className="text-sm font-mono text-fg break-all select-all">{enrollment.secret_base32}</code>
            </div>
            <button
              onClick={() => setStep('verify')}
              className="w-full rounded-md bg-accent text-bg-invert font-semibold px-4 py-2.5 text-sm hover:opacity-90"
            >
              I have scanned the code
            </button>
          </div>
        )}

        {/* Step 3: Verify TOTP code */}
        {step === 'verify' && (
          <div className="rounded-md border border-border bg-bg-elevated p-6 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Verify Code</h2>
            <p className="text-xs text-fg-muted">
              Enter the 6-digit code from your authenticator app to confirm setup.
            </p>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="000000"
              className="w-full h-12 rounded-md border border-border bg-bg-surface px-4 text-2xl font-mono tracking-[0.5em] text-center text-fg focus:outline-none focus:ring-2 focus:ring-accent"
              autoFocus
            />
            <button
              onClick={handleVerify}
              disabled={loading || code.length !== 6}
              className="w-full rounded-md bg-accent text-bg-invert font-semibold px-4 py-2.5 text-sm hover:opacity-90 disabled:opacity-40"
            >
              {loading ? 'Verifying...' : 'Verify & Activate'}
            </button>
          </div>
        )}

        {/* Step 4: Generate backup codes */}
        {step === 'backup' && (
          <div className="rounded-md border border-border bg-bg-elevated p-6 space-y-4">
            <div className="rounded-md border border-positive/40 bg-positive/10 p-3 text-sm text-positive">
              MFA activated successfully!
            </div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Backup Codes</h2>
            <p className="text-xs text-fg-muted">
              Generate 10 single-use backup codes in case you lose access to your authenticator.
              Enter your current TOTP code to generate them.
            </p>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="000000"
              className="w-full h-12 rounded-md border border-border bg-bg-surface px-4 text-2xl font-mono tracking-[0.5em] text-center text-fg focus:outline-none focus:ring-2 focus:ring-accent"
            />
            <button
              onClick={handleGenerateBackupCodes}
              disabled={loading || code.length !== 6}
              className="w-full rounded-md bg-accent text-bg-invert font-semibold px-4 py-2.5 text-sm hover:opacity-90 disabled:opacity-40"
            >
              {loading ? 'Generating...' : 'Generate Backup Codes'}
            </button>
            <button
              onClick={() => setStep('done')}
              className="w-full text-center text-sm text-fg-muted hover:text-fg"
            >
              Skip for now
            </button>
          </div>
        )}

        {/* Step 5: Show backup codes */}
        {step === 'done' && (
          <div className="rounded-md border border-border bg-bg-elevated p-6 space-y-4">
            <div className="rounded-md border border-positive/40 bg-positive/10 p-3 text-sm text-positive">
              MFA setup complete!
            </div>
            {backupCodes.length > 0 && (
              <>
                <h2 className="text-sm font-semibold uppercase tracking-wider text-fg">Your Backup Codes</h2>
                <p className="text-xs text-negative font-semibold">
                  Save these codes in a secure location. Each code can only be used once.
                  You will not be able to see them again.
                </p>
                <div className="grid grid-cols-2 gap-2 bg-bg-surface rounded-md p-4">
                  {backupCodes.map((c, i) => (
                    <code key={i} className="text-sm font-mono text-fg text-center py-1">
                      {c}
                    </code>
                  ))}
                </div>
              </>
            )}
            <Link
              href="/dashboard"
              className="block w-full text-center rounded-md bg-accent text-bg-invert font-semibold px-4 py-2.5 text-sm hover:opacity-90"
            >
              Continue to Dashboard
            </Link>
          </div>
        )}

        <p className="text-sm text-fg-muted text-center">
          <Link href="/login" className="text-accent hover:underline">
            Back to sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
