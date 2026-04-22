'use client';

import { useQuery, useMutation, UseQueryOptions } from '@tanstack/react-query';
import { apiFetch } from './api';
import { useAuthStore } from '@/stores/auth-store';

/** Token-aware fetch for UI hooks. */
export function useApi() {
  const token = useAuthStore((s) => s.accessToken);

  return {
    get: <T,>(path: string) => apiFetch<T>(path, { method: 'GET', token: token ?? undefined }),
    post: <T, B = unknown>(path: string, body: B) =>
      apiFetch<T>(path, {
        method: 'POST',
        body: body === undefined ? undefined : JSON.stringify(body),
        token: token ?? undefined,
      }),
    token,
  };
}

export function useApiQuery<T>(
  key: readonly unknown[],
  path: string,
  opts?: Omit<UseQueryOptions<T>, 'queryKey' | 'queryFn'>,
) {
  const { get } = useApi();
  return useQuery<T>({
    queryKey: key,
    queryFn: () => get<T>(path),
    ...opts,
  });
}

export function useApiMutation<TResp, TBody>(path: string) {
  const { post } = useApi();
  return useMutation<TResp, unknown, TBody>({
    mutationFn: (body) => post<TResp, TBody>(path, body),
  });
}
