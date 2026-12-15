import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from 'react';
import { login as loginApi, fetchMe } from '../lib/api';
import { isStaffRole, type StaffRole } from '../lib/roles';

interface AuthContextValue {
  isAuthenticated: boolean;
  username: string | null;
  /** null until known (an older session is checked with /auth/me on load). */
  role: StaffRole | null;
  login: (username: string, password: string) => Promise<StaffRole | null>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function storedRole(): StaffRole | null {
  const value = localStorage.getItem('ecobel_role');
  return isStaffRole(value) ? value : null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(localStorage.getItem('ecobel_token'));
  const [username, setUsername] = useState<string | null>(localStorage.getItem('ecobel_username'));
  const [role, setRole] = useState<StaffRole | null>(storedRole);

  const rememberRole = useCallback((value: unknown) => {
    const next = isStaffRole(value) ? value : null;
    if (next) localStorage.setItem('ecobel_role', next);
    else localStorage.removeItem('ecobel_role');
    setRole(next);
    return next;
  }, []);

  // The role is checked again on every load: a change made with
  // create_admin.py applies without signing out (the API enforces it anyway).
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    fetchMe()
      .then((me) => {
        if (!cancelled) rememberRole(me.role);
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
      const { access_token, role: signedInRole } = await loginApi(u, p);
      localStorage.setItem('ecobel_token', access_token);
      localStorage.setItem('ecobel_username', u);
      setToken(access_token);
      setUsername(u);
      return rememberRole(signedInRole);
    },
    [rememberRole],
  );

  const logout = useCallback(() => {
    localStorage.removeItem('ecobel_token');
    localStorage.removeItem('ecobel_username');
    localStorage.removeItem('ecobel_role');
    setToken(null);
    setUsername(null);
    setRole(null);
  }, []);

  return (
    <AuthContext.Provider value={{ isAuthenticated: !!token, username, role, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
