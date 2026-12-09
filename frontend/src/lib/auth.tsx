import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, notifyLogout, tokens } from "./api";
import type { User } from "./types";

interface RegisterData {
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  accept_terms: boolean;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  notice: string | null;
  clearNotice: () => void;
  login: (email: string, password: string) => Promise<User>;
  register: (data: RegisterData) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(!!tokens.access());
  const [notice, setNotice] = useState<string | null>(null);

  const reload = useCallback(async () => {
    if (!tokens.access()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api.get<User>("/api/auth/me/"));
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    const onLogout = (event: Event) => {
      const reason = (event as CustomEvent<string | undefined>).detail;
      setUser(null);
      queryClient.clear();
      if (reason) setNotice(reason);
    };
    window.addEventListener("auth:logout", onLogout);
    return () => window.removeEventListener("auth:logout", onLogout);
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      notice,
      clearNotice: () => setNotice(null),
      async login(email, password) {
        const data = await api.post<{ access: string; refresh: string; user: User }>("/api/auth/login/", { email, password }, { auth: false });
        tokens.set(data.access, data.refresh);
        queryClient.clear();
        setUser(data.user);
        setNotice(null);
        return data.user;
      },
      async register(data) {
        await api.post("/api/auth/register/", data, { auth: false });
      },
      async logout() {
        const refresh = tokens.refresh();
        try {
          if (refresh && tokens.access()) await api.post("/api/auth/logout/", { refresh });
        } catch {
          /* le jeton peut déjà être expiré : on se déconnecte quand même */
        }
        notifyLogout();
      },
      reload,
      setUser,
    }),
    [user, loading, notice, queryClient, reload]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth doit être utilisé dans <AuthProvider>");
  return ctx;
}
