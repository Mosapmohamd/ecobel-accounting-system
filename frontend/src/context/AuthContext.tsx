import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from 'react';
import { login as loginApi, fetchMe } from '../lib/api';
import { isStaffRole, type StaffRole } from '../lib/roles';

interface AuthContextValue {
  isAuthenticated: boolean;
  username: string | null;
  /** null until known (an older session is checked with /auth/me on load). */
  role: StaffRole | null;
  /** The pages a read-only account may open (empty for the other roles). */
  permissions: string[];
  login: (username: string, password: string) => Promise<{ role: StaffRole | null; permissions: string[] }>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function storedRole(): StaffRole | null {
  const value = localStorage.getItem('ecobel_role');
  return isStaffRole(value) ? value : null;
}

function storedPermissions(): string[] {
  try {
    const value = JSON.parse(localStorage.getItem('ecobel_permissions') || '[]');
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
  } catch {
    return [];
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(localStorage.getItem('ecobel_token'));
  const [username, setUsername] = useState<string | null>(localStorage.getItem('ecobel_username'));
  const [role, setRole] = useState<StaffRole | null>(storedRole);
  const [permissions, setPermissions] = useState<string[]>(storedPermissions);

  const rememberRole = useCallback((value: unknown, pages: unknown = []) => {
    const next = isStaffRole(value) ? value : null;
    const nextPages = next && Array.isArray(pages) ? pages.filter((p): p is string => typeof p === 'string') : [];
    if (next) localStorage.setItem('ecobel_role', next);
    else localStorage.removeItem('ecobel_role');
    localStorage.setItem('ecobel_permissions', JSON.stringify(nextPages));
    setRole(next);
    setPermissions(nextPages);
    return { role: next, permissions: nextPages };
  }, []);

  // The role is checked again on every load: a change made with
  // create_admin.py applies without signing out (the API enforces it anyway).
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    fetchMe()
      .then((me) => {
        if (!cancelled) rememberRole(me.role, me.permissions);
      })
      .catch(() => {
        /* a 401 signs out (lib/api.ts); keep the stored role otherwise */
      });
    return () => {
      cancelled = true;
    };
  }, [token, rememberRole]);

  const login = useCallback(
    async (u: string, p: string) => {
      const { access_token, role: signedInRole, permissions: signedInPages } = await loginApi(u, p);
      localStorage.setItem('ecobel_token', access_token);
      localStorage.setItem('ecobel_username', u);
      setToken(access_token);
      setUsername(u);
      return rememberRole(signedInRole, signedInPages);
    },
    [rememberRole],
  );

  const logout = useCallback(() => {
    localStorage.removeItem('ecobel_token');
    localStorage.removeItem('ecobel_username');
    localStorage.removeItem('ecobel_role');
    localStorage.removeItem('ecobel_permissions');
    setToken(null);
    setUsername(null);
    setRole(null);
    setPermissions([]);
  }, []);

  return (
    <AuthContext.Provider value={{ isAuthenticated: !!token, username, role, permissions, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
