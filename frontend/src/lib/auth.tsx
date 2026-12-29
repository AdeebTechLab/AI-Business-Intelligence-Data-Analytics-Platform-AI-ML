"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api, getToken, setToken } from "./api";
import type { AuthResult, User } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  signIn: (result: AuthResult) => void;
  signOut: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api<User>("/api/auth/me");
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
    const onUnauthorized = () => setUser(null);
    window.addEventListener("boardwise:unauthorized", onUnauthorized);
    return () =>
      window.removeEventListener("boardwise:unauthorized", onUnauthorized);
  }, [refreshUser]);

  const signIn = useCallback((result: AuthResult) => {
    setToken(result.access_token);
    setUser(result.user);
    setLoading(false);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api<{ logged_out: boolean }>("/api/auth/logout", {
        method: "POST",
      });
    } catch {
      // The token is cleared locally either way; the server may be down.
    } finally {
      setToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, loading, signIn, signOut, refreshUser, setUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
