import { X } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import clsx from "clsx";

export interface Toast {
  id: number;
  title: string;
  text?: string;
  tone?: "info" | "danger" | "success" | "error";
  link?: string;
}

const ToastContext = createContext<(t: Omit<Toast, "id">) => void>(() => {});

let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const remove = (id: number) => setToasts((list) => list.filter((t) => t.id !== id));

  const push = useCallback((toast: Omit<Toast, "id">) => {
    const id = nextId++;
    setToasts((list) => [...list.slice(-3), { ...toast, id }]);
    setTimeout(() => remove(id), toast.tone === "danger" ? 12000 : 5000);
  }, []);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="fixed right-4 bottom-4 z-50 flex w-80 flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={clsx(
              "card flex items-start gap-3 p-4 text-sm shadow-[0_8px_30px_-12px_rgba(24,23,27,0.18)]",
            )}
          >
            <span
              className={clsx(
                "mt-1.5 h-2 w-2 shrink-0 rounded-full",
                t.tone === "danger" && "bg-brand-500",
                t.tone === "error" && "bg-brand-400",
                t.tone === "success" && "bg-emerald-500",
                (!t.tone || t.tone === "info") && "bg-slate-400",
              )}
            />
            <div className="flex-1">
              <p className="font-medium text-slate-900">{t.title}</p>
              {t.text && <p className="mt-0.5 text-slate-500">{t.text}</p>}
              {t.link && (
                <Link to={t.link} className="mt-2 inline-block text-xs font-medium text-slate-900 underline underline-offset-4" onClick={() => remove(t.id)}>
                  Open
                </Link>
              )}
            </div>
            <button onClick={() => remove(t.id)} aria-label="Close" className="text-slate-400 hover:text-slate-700">
              <X size={16} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
