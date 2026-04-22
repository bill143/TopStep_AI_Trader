// API client wrapper - bound to NEXT_PUBLIC_API_URL; JWT via Authorization header.
// Transparently refreshes the access token on 401 via POST /auth/refresh and
// retries the original request once. On refresh failure, purges the session
// and redirects to /login.

import { useAuthStore } from '@/stores/auth-store';

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export interface ApiError {
  status: number;
  message: string;
  details?: unknown;
  requestId?: string;
}

interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  expires_in_seconds: number;
}

// Coalesce concurrent refresh attempts so simultaneous 401s share one network call.
let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  const state = useAuthStore.getState();
  const refreshToken = state.refreshToken;
  if (!refreshToken) return null;

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
        credentials: 'include',
      });
      if (!res.ok) return null;
      const pair = (await res.json()) as TokenPairResponse;
      useAuthStore.getState().setTokens(pair.access_token, pair.refresh_token);
      return pair.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

function purgeAndRedirect() {
  useAuthStore.getState().clear();
  if (
    typeof window !== 'undefined' &&
    !window.location.pathname.startsWith('/login')
  ) {
    window.location.assign('/login');
  }
}

async function rawFetch(
  path: string,
  options: RequestInit & { token?: string },
): Promise<Response> {
  const { token, headers, ...rest } = options;
  return fetch(`${API_URL}${path}`, {
    ...rest,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(headers ?? {}),
    },
    credentials: 'include',
  });
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string } = {},
): Promise<T> {
  let res = await rawFetch(path, options);

  // Never try to refresh on /auth/* itself: avoids recursing through
  // /auth/refresh and keeps "invalid credentials" from /auth/login clean.
  if (res.status === 401 && !path.startsWith('/auth/')) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      res = await rawFetch(path, { ...options, token: newToken });
      if (res.status === 401) purgeAndRedirect();
    } else {
      purgeAndRedirect();
    }
  }

  if (!res.ok) {
    let details: unknown = undefined;
    try {
      const body = await res.json();
      details = body?.error?.details ?? body;
    } catch {
      /* ignore - non-JSON error body */
    }
    const err: ApiError = {
      status: res.status,
      message: `API ${res.status} ${res.statusText}`,
      details,
      requestId: res.headers.get('x-request-id') ?? undefined,
    };
    throw err;
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
