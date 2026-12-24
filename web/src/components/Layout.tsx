import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import {
  Bot,
  Camera,
  FileText,
  HardHat,
  LayoutDashboard,
  LogOut,
  Map,
  Settings,
  ShieldAlert,
  Video,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { api } from "../api/client";
import type { Area, Summary } from "../api/types";
import { ErrorBoundary } from "./ErrorBoundary";
import { useAuth } from "../lib/auth";
import { useFilters, PRESETS } from "../lib/filters";
import { can, isoDay, ROLE_LABEL } from "../lib/format";
import { useLive } from "../lib/live";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/incidents", label: "Incidents", icon: ShieldAlert },
  { to: "/live", label: "Live feed", icon: Camera },
  { to: "/assistant", label: "Assistant", icon: Bot },
  { to: "/videos", label: "Videos", icon: Video },
  { to: "/areas", label: "Areas & zones", icon: Map },
  { to: "/reports", label: "Reports", icon: FileText },
];

function FilterBar() {
  const { filters, setFilters } = useFilters();
  const { data } = useQuery({ queryKey: ["areas"], queryFn: () => api.get<{ areas: Area[] }>("/areas") });
  const setDays = (days: number) => {
    const end = new Date();
    setFilters({ ...filters, start: isoDay(new Date(end.getTime() - (days - 1) * 86400000)), end: isoDay(end) });
  };
  const field = "rounded-full border-0 bg-transparent px-2 py-1 text-xs text-slate-600 outline-none hover:text-slate-900 focus:text-slate-900";
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="flex rounded-full border border-slate-200 bg-white p-0.5">
        {PRESETS.map((p) => (
          <button key={p.label} onClick={() => setDays(p.days)} className="rounded-full px-3 py-1 text-xs text-slate-500 transition hover:bg-slate-100 hover:text-slate-900">
            {p.label}
          </button>
        ))}
      </div>
      <div className="flex items-center rounded-full border border-slate-200 bg-white px-2">
        <input type="date" aria-label="From" className={field} value={filters.start} onChange={(e) => setFilters({ ...filters, start: e.target.value })} />
        <span className="text-xs text-slate-300">-</span>
        <input type="date" aria-label="To" className={field} value={filters.end} onChange={(e) => setFilters({ ...filters, end: e.target.value })} />
      </div>
      <select aria-label="Area" className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 outline-none hover:border-slate-300" value={filters.area} onChange={(e) => setFilters({ ...filters, area: e.target.value })}>
        <option value="">All areas</option>
        {data?.areas.map((a) => (
          <option key={a.id}>{a.name}</option>
        ))}
      </select>
    </div>
  );
}

const navClass = ({ isActive }: { isActive: boolean }) =>
  clsx(
    "flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] transition-colors",
    isActive ? "bg-white font-medium text-slate-900 ring-1 ring-slate-200/80" : "text-slate-500 hover:text-slate-900",
  );

export function Layout() {
  const { user, logout } = useAuth();
  const { connected } = useLive();
  const location = useLocation();
  const { data: summary } = useQuery({
    queryKey: ["stats", "open"],
    queryFn: () => api.get<Summary>("/stats/summary"),
    refetchInterval: 60000,
  });
  const open = summary ? summary.incidents.by_status.open : 0;
  const initials = (user?.name ?? "").split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r border-slate-200/70 px-4 py-6">
        <div className="mb-8 flex items-center gap-2.5 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-slate-900 text-brand-500">
            <HardHat size={16} />
          </span>
          <p className="text-[15px] font-medium tracking-tight text-slate-900">Site Safety</p>
        </div>
        <p className="eyebrow mb-2 px-3">Workspace</p>
        <nav className="flex-1 space-y-0.5">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={navClass}>
              <Icon size={16} strokeWidth={1.75} />
              <span className="flex-1">{label}</span>
              {to === "/incidents" && open > 0 && (
                <span className="rounded-full bg-brand-50 px-1.5 text-[11px] font-medium text-brand-700">{open}</span>
              )}
            </NavLink>
          ))}
          {can(user?.role, "viewer") && (
            <NavLink to="/settings" className={navClass}>
              <Settings size={16} strokeWidth={1.75} /> Settings
            </NavLink>
          )}
        </nav>
        <div className="flex items-center gap-3 px-2 pt-4">
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-200 text-[11px] font-medium text-slate-700">{initials}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-[13px] font-medium text-slate-900">{user?.name}</p>
            <p className="text-[11px] text-slate-500">{user && ROLE_LABEL[user.role]}</p>
          </div>
          <button onClick={logout} title="Sign out" aria-label="Sign out" className="rounded-full p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-900">
            <LogOut size={15} />
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 bg-slate-50/85 px-10 py-4 backdrop-blur">
          <FilterBar />
          <span className="flex items-center gap-2 text-xs text-slate-500" title="Live connection to the cameras">
            <span className="relative flex h-2 w-2">
              {connected && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />}
              <span className={clsx("relative h-2 w-2 rounded-full", connected ? "bg-emerald-500" : "bg-slate-300")} />
            </span>
            {connected ? "Live" : "Offline"}
          </span>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-10 pb-16 pt-6">
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
