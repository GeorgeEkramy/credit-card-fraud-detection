import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useMemo, useState } from "react";
import * as api from "./api";
import type { Session } from "./types";

interface Auth {
  session: Session | null;
  restoring: boolean;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [restoring, setRestoring] = useState(true);
  const queries = useQueryClient();

  useEffect(() => {
    api.setSignOutHandler(() => setSession(null));
    api
      .refreshSession()
      .then(setSession)
      .catch(() => setSession(null))
      .finally(() => setRestoring(false));
  }, []);

  const value = useMemo<Auth>(
    () => ({
      session,
      restoring,
      signIn: async (username, password) => setSession(await api.login(username, password)),
      signOut: async () => {
        await api.logout();
        queries.clear(); // the next user must not see cached data
        setSession(null);
      },
    }),
    [session, restoring, queries],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs an AuthProvider");
  return auth;
}
