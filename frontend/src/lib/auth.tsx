import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useMemo, useState } from "react";
import * as api from "./api";
import { msg } from "../i18n";
import { AppError } from "./errors";
import type { Session } from "./types";

interface Auth {
  session: Session | null;
  restoring: boolean;
  /** Why the person is looking at the sign-in page, if not by choice. */
  notice: AppError | null;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [restoring, setRestoring] = useState(true);
  const [notice, setNotice] = useState<AppError | null>(null);
  const queries = useQueryClient();

  useEffect(() => {
    api.setSignOutHandler(() => {
      queries.clear();
      setSession(null);
      setNotice(new AppError(msg("Your session has ended. Please sign in again."), {}, 401));
    });
    api
      .refreshSession()
      .then(setSession)
      .catch((error) => setNotice(error instanceof AppError ? error : null))
      .finally(() => setRestoring(false));
  }, [queries]);

  const value = useMemo<Auth>(
    () => ({
      session,
      restoring,
      notice,
      signIn: async (username, password) => {
        setSession(await api.login(username, password));
        setNotice(null);
      },
      signOut: async () => {
        await api.logout();
        queries.clear(); // the next user must not see cached data
        setSession(null);
      },
    }),
    [session, restoring, notice, queries],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs an AuthProvider");
  return auth;
}
