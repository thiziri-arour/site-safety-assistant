import { useQuery } from "@tanstack/react-query";
import { Radio } from "lucide-react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Incident, Page, Run } from "../api/types";
import { Empty, PageHeader, Panel, SeverityBadge, StatusBadge, TypeLabel } from "../components/ui";
import { dateTime, timeAgo } from "../lib/format";
import { useLive } from "../lib/live";

export function Live() {
  const { connected, feed } = useLive();
  const recent = useQuery({ queryKey: ["incidents", "recent"], queryFn: () => api.get<Page<Incident>>("/incidents", { page_size: 12, status: "" }) });
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api.get<Run[]>("/runs") });
  const active = runs.data?.filter((r) => r.status === "queued" || r.status === "processing") ?? [];

  const seen = new Set(feed.map((i) => i.id));
  const items = [...feed, ...(recent.data?.items.filter((i) => !seen.has(i.id)) ?? [])].slice(0, 24);

  return (
    <>
      <PageHeader
        eyebrow="Real time"
        title="Live feed"
        subtitle="New incidents show up here a few seconds after a camera detects them. Danger zone entries also pop up on every page."
        actions={
          <span className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs ${connected ? "border-emerald-200 text-emerald-700" : "border-slate-200 text-slate-500"}`}>
            <Radio size={14} className={connected ? "animate-pulse" : ""} /> {connected ? "Connected" : "Reconnecting"}
          </span>
        }
      />

      {active.length > 0 && (
        <Panel title="Videos being analyzed" className="mb-6">
          <ul className="space-y-3">
            {active.map((r) => (
              <li key={r.id} className="text-sm">
                <div className="flex justify-between">
                  <span className="text-slate-800">{r.filename} <span className="text-slate-400">· {r.area}</span></span>
                  <span className="text-slate-500">{r.status === "queued" ? "waiting" : `${Math.round(r.progress)}%`}</span>
                </div>
                <div className="mt-2 h-1 rounded-full bg-slate-100">
                  <div className="h-1 rounded-full bg-brand-500 transition-all" style={{ width: `${r.progress}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      {items.length === 0 ? (
        <Empty>No incidents yet.</Empty>
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {items.map((i) => (
            <Link key={i.id} to={`/incidents/${i.id}`} className={`card group overflow-hidden transition hover:border-slate-300 ${seen.has(i.id) ? "ring-1 ring-brand-400" : ""}`}>
              {i.snapshot_url ? <img src={i.snapshot_url} alt="" className="aspect-video w-full object-cover transition duration-500 group-hover:scale-[1.02]" /> : <div className="aspect-video bg-slate-100" />}
              <div className="space-y-1.5 p-4 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <TypeLabel type={i.type} />
                  <SeverityBadge severity={i.severity} />
                </div>
                <p className="text-slate-500">{i.area}{i.zone ? ` · ${i.zone}` : ""}</p>
                <div className="flex items-center justify-between pt-1 text-xs text-slate-400">
                  <span title={dateTime(i.occurred_at)}>{seen.has(i.id) ? <span className="text-brand-600">new</span> : timeAgo(i.occurred_at)}</span>
                  <StatusBadge status={i.status} />
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
