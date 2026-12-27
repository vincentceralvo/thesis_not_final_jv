"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { CircleAlert, CircleCheck } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";

type Toast = { id: number; text: string; bad: boolean };
const ToastContext = createContext<(text: string, kind?: "good" | "bad") => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  }));
  const [toasts, setToasts] = useState<Toast[]>([]);
  const show = useCallback((text: string, kind: "good" | "bad" = "good") => {
    const id = Date.now() + Math.random();
    setToasts((all) => [...all.slice(-2), { id, text, bad: kind === "bad" }]);
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), kind === "bad" ? 8000 : 4500);
  }, []);
  return (
    <QueryClientProvider client={client}>
      <ToastContext.Provider value={show}>
        {children}
        <div aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-center gap-2 sm:left-auto sm:right-6 sm:items-end">
          {toasts.map((t) => (
            <div key={t.id} className="pointer-events-auto flex max-w-md items-start gap-2.5 rounded-xl bg-ink px-4 py-3 text-sm text-ivory shadow-soft">
              {t.bad ? <CircleAlert className="mt-0.5 size-4 shrink-0 text-sand" aria-hidden /> : <CircleCheck className="mt-0.5 size-4 shrink-0 text-sand" aria-hidden />}
              {t.text}
            </div>
          ))}
        </div>
      </ToastContext.Provider>
    </QueryClientProvider>
  );
}
