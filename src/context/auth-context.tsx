/**
 * HelioWise Authentication Context
 * Manages user identity, session state, SecureStore persistence, and token lifecycle.
 */

import React, { createContext, useContext, useState, useEffect } from 'react';
import { api, setAuthToken } from '../services/api';
import { storage } from '../services/storage';

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone?: string | null;
  role: string;
  primary_installation_id?: string | null;
  created_at?: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (payload: { email: string; password: string; full_name: string; phone?: string; role?: string }) => Promise<void>;
  logout: () => Promise<void>;
  updateProfile: (payload: { full_name?: string; phone?: string; primary_installation_id?: string }) => Promise<void>;
  refreshUser: () => Promise<void>;
}

let moduleUser: User | null = null;
let moduleToken: string | null = null;
const sessionListeners = new Set<(u: User | null, t: string | null) => void>();

function notifySession(u: User | null, t: string | null) {
  moduleUser = u;
  moduleToken = t;
  sessionListeners.forEach((listener) => {
    try {
      listener(u, t);
    } catch (e) {
      console.warn('[Auth] Session listener error:', e);
    }
  });
}

const defaultAuthContext: AuthContextType = {
  user: null,
  token: null,
  isLoading: false,
  login: async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setAuthToken(res.access_token);
    await storage.setToken(res.access_token);
    await storage.setUser(res.user);
    notifySession(res.user, res.access_token);
  },
  signup: async (payload) => {
    const res = await api.signup(payload);
    setAuthToken(res.access_token);
    await storage.setToken(res.access_token);
    await storage.setUser(res.user);
    notifySession(res.user, res.access_token);
  },
  logout: async () => {
    await storage.clearSession();
    setAuthToken(null);
    notifySession(null, null);
  },
  updateProfile: async (payload) => {
    const updatedUser = await api.updateProfile(payload);
    await storage.setUser(updatedUser);
    notifySession(updatedUser, moduleToken);
  },
  refreshUser: async () => {
    try {
      const verified = await api.getMe();
      await storage.setUser(verified);
      notifySession(verified, moduleToken);
    } catch (e) {
      console.warn('[Auth] refreshUser failed:', e);
    }
  },
};

const AuthContext = createContext<AuthContextType>(defaultAuthContext);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(moduleUser);
  const [token, setToken] = useState<string | null>(moduleToken);
  const [isLoading, setIsLoading] = useState(true);

  // Sync module state changes with local component state
  useEffect(() => {
    const listener = (u: User | null, t: string | null) => {
      setUser(u);
      setToken(t);
    };
    sessionListeners.add(listener);
    return () => {
      sessionListeners.delete(listener);
    };
  }, []);

  // Restore authenticated session from SecureStore on startup
  useEffect(() => {
    async function restoreSession() {
      try {
        const storedToken = await storage.getToken();
        const storedUser = await storage.getUser();

        if (storedToken && storedUser) {
          setAuthToken(storedToken);
          setToken(storedToken);
          setUser(storedUser);
          notifySession(storedUser, storedToken);

          // Verify token validity against backend /auth/me
          try {
            const verifiedUser = await api.getMe();
            setUser(verifiedUser);
            await storage.setUser(verifiedUser);
            notifySession(verifiedUser, storedToken);
          } catch (verifyErr) {
            console.warn('[Auth] Stored session expired or invalid:', verifyErr);
            // Session expired
            await storage.clearSession();
            setAuthToken(null);
            setToken(null);
            setUser(null);
            notifySession(null, null);
          }
        }
      } catch (err) {
        console.warn('[Auth] Failed to restore session:', err);
      } finally {
        setIsLoading(false);
      }
    }

    restoreSession();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setAuthToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    await storage.setToken(res.access_token);
    await storage.setUser(res.user);
    notifySession(res.user, res.access_token);
  };

  const signup = async (payload: { email: string; password: string; full_name: string; phone?: string; role?: string }) => {
    const res = await api.signup(payload);
    setAuthToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    await storage.setToken(res.access_token);
    await storage.setUser(res.user);
    notifySession(res.user, res.access_token);
  };

  const logout = async () => {
    await storage.clearSession();
    setAuthToken(null);
    setToken(null);
    setUser(null);
    notifySession(null, null);
  };

  const updateProfile = async (payload: { full_name?: string; phone?: string; primary_installation_id?: string }) => {
    const updatedUser = await api.updateProfile(payload);
    setUser(updatedUser);
    await storage.setUser(updatedUser);
    notifySession(updatedUser, token);
  };

  const refreshUser = async () => {
    try {
      const verified = await api.getMe();
      setUser(verified);
      await storage.setUser(verified);
      notifySession(verified, token);
    } catch (e) {
      console.warn('[Auth] Failed to refresh user:', e);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user: user || moduleUser,
        token: token || moduleToken,
        isLoading,
        login,
        signup,
        logout,
        updateProfile,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = (): AuthContextType => {
  const ctx = useContext(AuthContext);
  // Ensure functions are never undefined even if context was mocked or corrupted
  return {
    user: ctx?.user ?? moduleUser,
    token: ctx?.token ?? moduleToken,
    isLoading: ctx?.isLoading ?? false,
    login: ctx?.login ?? defaultAuthContext.login,
    signup: ctx?.signup ?? defaultAuthContext.signup,
    logout: ctx?.logout ?? defaultAuthContext.logout,
    updateProfile: ctx?.updateProfile ?? defaultAuthContext.updateProfile,
    refreshUser: ctx?.refreshUser ?? defaultAuthContext.refreshUser,
  };
};

