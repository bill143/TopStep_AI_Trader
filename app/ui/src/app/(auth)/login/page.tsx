'use client';

import { useState, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiFetch, type ApiError } from '@/lib/api';
import { useAuthStore } from '@/stores/auth-store';
import { Button } from '@/components/ui/Button';
import { Card, CardBody, CardHeader, CardTitle } from '@/components/ui/Card';

interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  expires_in_seconds: number;
}

interface MePayload {
  email: string;
  role: 'admin' | 'trader' | 'viewer';
}

export default function LoginPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfa, setMfa] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const body = {
        email,
        password,
        ...(mfa ? { mfa_code: mfa } : {}),
      };
      const pair = await apiFetch<TokenPair>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      const me = await apiFetch<MePayload>('/auth/me', { token: pair.access_token });
      setSession(pair.access_token, pair.refresh_token, me.email, me.role);
      router.push('/dashboard');
    } catch (err) {
      const apiErr = err as ApiError;
      setError(apiErr.message ?? 'login failed');
    } finally {
      setPending(false);
    }
  };

  return (
    <main className="min-h-screen flex items-center justify-center px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Sign in</CardTitle>
        </CardHeader>
        <CardBody>
          <form onSubmit={onSubmit} className="flex flex-col gap-4">
            <Field
              label="Email"
              type="email"
              value={email}
              onChange={setEmail}
              required
              autoComplete="email"
            />
            <Field
              label="Password"
              type="password"
              value={password}
              onChange={setPassword}
              required
              autoComplete="current-password"
            />
            <Field
              label="MFA code (if enabled)"
              type="text"
              value={mfa}
              onChange={setMfa}
              autoComplete="one-time-code"
              inputMode="numeric"
              maxLength={6}
            />
            {error && (
              <div className="bg-negative-muted/40 border border-negative/40 text-negative text-sm px-3 py-2 rounded-md">
                {error}
              </div>
            )}
            <Button type="submit" disabled={pending}>
              {pending ? 'Signing in…' : 'Sign in'}
            </Button>
            <p className="text-sm text-fg-muted text-center">
              No account?{' '}
              <Link href="/register" className="text-accent hover:underline">
                Register
              </Link>
            </p>
          </form>
        </CardBody>
      </Card>
    </main>
  );
}

interface FieldProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'onChange'> {
  label: string;
  onChange: (v: string) => void;
}

function Field({ label, onChange, ...rest }: FieldProps) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-semibold text-fg-muted uppercase tracking-wider">{label}</span>
      <input
        {...rest}
        onChange={(e) => onChange(e.target.value)}
        className="bg-bg border border-border-strong rounded-md px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus-visible:border-accent"
      />
    </label>
  );
}
