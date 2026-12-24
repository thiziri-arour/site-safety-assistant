import clsx from "clsx";
import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";

import type { IncidentStatus, Severity, ViolationType } from "../api/types";
import { SEVERITY_STYLE, STATUS_LABEL, STATUS_STYLE, TYPE_COLOR, TYPE_LABEL } from "../lib/format";

export function StatusBadge({ status, compact }: { status: IncidentStatus; compact?: boolean }) {
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-xs text-slate-600" title={STATUS_LABEL[status]}>
      <span className={clsx("rounded-full", compact ? "h-2 w-2" : "h-1.5 w-1.5", STATUS_STYLE[status])} />
      {compact ? <span className="sr-only">{STATUS_LABEL[status]}</span> : STATUS_LABEL[status]}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={clsx("inline-flex rounded-full border px-2 py-px text-[10px] font-medium uppercase tracking-wider", SEVERITY_STYLE[severity])}>
      {severity}
    </span>
  );
}

export function TypeLabel({ type }: { type: ViolationType }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap font-medium text-slate-800">
      <span className="h-2 w-2 rounded-full" style={{ background: TYPE_COLOR[type] }} />
      {TYPE_LABEL[type]}
    </span>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "bad" | "good" }) {
  return (
    <div className="px-6 py-5">
      <p className="eyebrow">{label}</p>
      <p className={clsx("mt-3 text-[32px] font-light leading-none tracking-tight tabular-nums text-slate-900", tone === "bad" && "!text-brand-600")}>
        {value}
      </p>
      {hint && <p className="mt-2 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

// a row of stats in one card, split by thin lines
export function StatRow({ children }: { children: ReactNode }) {
  return <div className="card grid grid-cols-2 divide-slate-100 lg:grid-cols-4 lg:divide-x [&>*:nth-child(-n+2)]:max-lg:border-b [&>*:nth-child(-n+2)]:max-lg:border-slate-100">{children}</div>;
}

export function PageHeader({ title, subtitle, eyebrow, actions }: { title: string; subtitle?: string; eyebrow?: string; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1 className="text-[28px] font-medium leading-tight tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, children, actions, className }: { title?: string; children: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <section className={clsx("card p-6", className)}>
      {(title || actions) && (
        <div className="mb-5 flex items-center justify-between gap-3">
          {title && <h2 className="text-sm font-medium text-slate-900">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-400">
      <Loader2 className="animate-spin" size={16} /> {label}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="py-12 text-center text-sm text-slate-400">{children}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  return (
    <div className="rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-700">
      {error instanceof Error ? error.message : "Something went wrong"}
    </div>
  );
}
