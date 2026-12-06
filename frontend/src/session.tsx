import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, createContext, useCallback, useContext, useRef, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { ApiError, type Page, type User, api } from "./api";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<User>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: 60_000,
  });
}

/** The signed-in user. Only use under <RequireSignIn>. */
export function useUser(): User {
  const { data } = useMe();
  if (!data) throw new Error("useUser needs a signed-in user");
  return data;
}

/** Colleagues of the signed-in user, to show and pick assignees. */
export function useAgents() {
  return useQuery({ queryKey: ["agents"], queryFn: () => api<Page<User>>("/tenant/agents?per_page=100") });
}

export function useSignOut() {
  const client = useQueryClient();
  return async () => {
    await api("/auth/sign-out", { method: "POST" }).catch(() => undefined);
    client.clear();
    client.setQueryData(["me"], null);
  };
}

export function RequireSignIn({ children }: { children: ReactNode }) {
  const { data, isPending, error } = useMe();
  const location = useLocation();
  if (isPending) return <p className="page-status">Loading…</p>;
  if (error) return <p className="page-status">{error.message}</p>;
  if (!data) return <Navigate to={`/sign-in?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  return children;
}

// --- Toasts -------------------------------------------------------------------

const ToastContext = createContext<(message: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((text: string) => {
    window.clearTimeout(timer.current);
    setMessage(text);
    timer.current = window.setTimeout(() => setMessage(""), 4000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="toast-region" aria-live="polite" role="status">
        {message && <div className="toast">{message}</div>}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
