import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { CheckCheck, Download, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, download } from "../api/client";
import type { Incident, IncidentStatus, Page } from "../api/types";
import { Empty, ErrorBox, PageHeader, SeverityBadge, Spinner, StatusBadge, TypeLabel } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useFilters } from "../lib/filters";
import { can, dateTime, pct, STATUS_LABEL, TYPE_LABEL } from "../lib/format";
import { useToast } from "../lib/toast";

const TABS: { key: string; label: string }[] = [
  { key: "open,acknowledged", label: "To handle" },
  { key: "open", label: STATUS_LABEL.open },
  { key: "acknowledged", label: STATUS_LABEL.acknowledged },
  { key: "resolved", label: STATUS_LABEL.resolved },
  { key: "false_positive", label: STATUS_LABEL.false_positive },
  { key: "", label: "All" },
];

export function Incidents() {
  const { filters } = useFilters();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const [selected, setSelected] = useState<number[]>([]);

  const status = search.get("status") ?? "open,acknowledged";
  const type = search.get("type") ?? "";
  const severity = search.get("severity") ?? "";
  const assignee = search.get("assignee") ?? "";
  const page = Number(search.get("page") ?? 1);
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(search);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setSearch(next);
    setSelected([]);
  };

  const statusParam = status === "all" ? "" : status;
  const params = { ...filters, status: statusParam, type, severity, assignee, page, page_size: 20 };
  const { data, isLoading, error } = useQuery({
    queryKey: ["incidents", "list", params],
    queryFn: () => api.get<Page<Incident>>("/incidents", params),
    placeholderData: keepPreviousData,
  });

  const bulk = useMutation({
    mutationFn: (next: IncidentStatus) => api.post<{ updated: number }>("/incidents/bulk", { ids: selected, status: next }),
    onSuccess: (res) => {
      toast({ tone: "success", title: `${res.updated} incident(s) updated` });
      setSelected([]);
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: (e) => toast({ tone: "error", title: "Update failed", text: String(e) }),
  });

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const allIds = data?.items.map((i) => i.id) ?? [];
  const manager = can(user?.role, "manager");

  return (
    <>
      <PageHeader
        eyebrow="Workflow"
        title="Incidents"
        subtitle="Every violation found by the cameras. Acknowledge it, assign it, then resolve it or mark it as a false alarm."
        actions={
          <button className="btn-secondary" onClick={() => download("/incidents/export.csv", { ...filters, status: statusParam, type, severity }, "incidents.csv")}>
            <Download size={16} /> Export CSV
          </button>
        }
      />

      <div className="mb-5 flex flex-wrap items-center gap-2">
        <div className="seg">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => set("status", t.key || "all")}
              className={clsx("seg-item", (status === t.key || (status === "all" && !t.key)) && "seg-active")}
            >
              {t.label}
            </button>
          ))}
        </div>
        <select aria-label="Type" className="pill-select" value={type} onChange={(e) => set("type", e.target.value)}>
          <option value="">All types</option>
          {Object.entries(TYPE_LABEL).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <select aria-label="Severity" className="pill-select" value={severity} onChange={(e) => set("severity", e.target.value)}>
          <option value="">All severities</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
        </select>
        <select aria-label="Assignee" className="pill-select" value={assignee} onChange={(e) => set("assignee", e.target.value)}>
          <option value="">Anyone</option>
          <option value="me">Assigned to me</option>
          <option value="none">Not assigned</option>
        </select>
      </div>

      {manager && selected.length > 0 && (
        <div className="mb-4 flex items-center gap-2 rounded-full bg-slate-900 py-1.5 pl-5 pr-1.5 text-sm text-white">
          <span className="mr-auto">
          {selected.length} selected</span>
          <button className="btn py-1 text-white/80 hover:bg-white/10 hover:text-white" onClick={() => bulk.mutate("acknowledged")}>
            Acknowledge
          </button>
          <button className="btn py-1 text-white/80 hover:bg-white/10 hover:text-white" onClick={() => bulk.mutate("resolved")}>
            <CheckCheck size={15} /> Resolve
          </button>
          <button className="btn py-1 text-white/80 hover:bg-white/10 hover:text-white" onClick={() => bulk.mutate("false_positive")}>
            <XCircle size={15} /> False alarm
          </button>
        </div>
      )}

      {error && <ErrorBox error={error} />}
      <div className="card overflow-x-auto">
        {isLoading ? (
          <Spinner />
        ) : !data?.items.length ? (
          <Empty>No incidents match these filters.</Empty>
        ) : (
          <table className="w-full text-sm">
            <thead className="border-b border-slate-100">
              <tr>
                {manager && (
                  <th className="th w-10">
                    <input
                      type="checkbox"
                      aria-label="Select all"
                      checked={selected.length === allIds.length}
                      onChange={(e) => setSelected(e.target.checked ? allIds : [])}
                    />
                  </th>
                )}
                <th className="th">Snapshot</th>
                <th className="th">Incident</th>
                <th className="th">Area</th>
                <th className="th">When</th>
                <th className="th">Confidence</th>
                <th className="th">Assigned to</th>
                <th className="th">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100/80">
              {data.items.map((i) => (
                <tr key={i.id} className="transition-colors hover:bg-slate-50/70">
                  {manager && (
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        aria-label={`Select incident ${i.id}`}
                        checked={selected.includes(i.id)}
                        onChange={(e) => setSelected((s) => (e.target.checked ? [...s, i.id] : s.filter((x) => x !== i.id)))}
                      />
                    </td>
                  )}
                  <td className="px-4 py-3">
                    <Link to={`/incidents/${i.id}`}>
                      {i.snapshot_url ? <img src={i.snapshot_url} alt="" loading="lazy" className="h-11 w-[72px] rounded-lg object-cover" /> : <div className="h-11 w-[72px] rounded-lg bg-slate-100" />}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <Link to={`/incidents/${i.id}`} className="flex items-center gap-2">
                      <TypeLabel type={i.type} />
                      <SeverityBadge severity={i.severity} />
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-400">#{i.id} · worker {i.worker}</p>
                  </td>
                  <td className="px-4 py-3">
                    {i.area}
                    {i.zone && <p className="mt-0.5 text-xs text-slate-400">{i.zone}</p>}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600">{dateTime(i.occurred_at)}</td>
                  <td className="px-4 py-3 tabular-nums text-slate-600">{pct(i.confidence)}</td>
                  <td className="px-4 py-3">{i.assignee?.name ?? <span className="text-slate-400">-</span>}</td>
                  <td className="px-4 py-3"><StatusBadge status={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {data && data.total > data.page_size && (
        <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
          <span>{data.total} incidents</span>
          <div className="flex items-center gap-2">
            <button className="btn-secondary py-1" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>Previous</button>
            Page {page} of {pages}
            <button className="btn-secondary py-1" disabled={page >= pages} onClick={() => set("page", String(page + 1))}>Next</button>
          </div>
        </div>
      )}
    </>
  );
}
