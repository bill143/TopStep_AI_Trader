import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type UserRole = 'admin' | 'trader' | 'viewer';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  email: string | null;
  role: UserRole | null;
  setSession: (
    accessToken: string,
    refreshToken: string,
    email: string,
    role: UserRole,
  ) => void;
  setTokens: (accessToken: string, refreshToken: string) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      email: null,
      role: null,
      setSession: (accessToken, refreshToken, email, role) =>
        set({ accessToken, refreshToken, email, role }),
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      clear: () => set({ accessToken: null, refreshToken: null, email: null, role: null }),
    }),
    {
      name: 'topstep-auth',
      // Both tokens persist to localStorage for the dev UI. Design debt: refresh
      // token SHOULD live in an httpOnly cookie set by the backend; see
      // _extraction_reports/40_auth_store_wiring.md for the follow-up.
      partialize: (s) => ({
        accessToken: s.accessToken,
        refreshToken: s.refreshToken,
        email: s.email,
        role: s.role,
      }),
    },
  ),
);
