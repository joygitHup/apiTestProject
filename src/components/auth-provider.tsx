'use client';

import { useRouter } from 'next/navigation';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react';

import { apiRequest, logoutSession, tokenStore } from '@/lib/api';
import type { User } from '@/lib/types';

interface LoginResponse {
  access: string;
  refresh: string;
  user: User;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  loginWithSso: (ticket: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<User>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!tokenStore.access) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    apiRequest<User>('/auth/me/')
      .then((profile) => {
        if (!cancelled) setUser(profile);
      })
      .catch(() => {
        tokenStore.clear();
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(
    async (username: string, password: string) => {
      const data = await apiRequest<LoginResponse>('/auth/login/', {
        method: 'POST',
        body: { username, password },
      });
      tokenStore.set(data.access, data.refresh);
      setUser(data.user);
      router.replace('/');
    },
    [router]
  );

  const loginWithSso = useCallback(async (ticket: string) => {
    const data = await apiRequest<LoginResponse>('/auth/sso/exchange/', {
      method: 'POST',
      body: { ticket },
    });
    tokenStore.set(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const logout = useCallback(async () => {
    await logoutSession();
    setUser(null);
    router.replace('/login');
  }, [router]);

  const refresh = useCallback(async () => {
    const profile = await apiRequest<User>('/auth/me/');
    setUser(profile);
    return profile;
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, loading, login, loginWithSso, logout, refresh }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth 必须在 AuthProvider 内使用');
  }
  return context;
}
