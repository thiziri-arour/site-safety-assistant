import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { api } from "../api/client";
import type { Incident, KeyCount, Page, Summary, TrendRow, ViolationType } from "../api/types";
import { Empty, ErrorBox, PageHeader, Panel, SeverityBadge, Spinner, Stat, StatRow, StatusBadge, TypeLabel } from "../components/ui";
import { useFilters } from "../lib/filters";
import { pct, shortDay, timeAgo, TYPE_COLOR, TYPE_LABEL } from "../lib/format";

const TOOLTIP = { borderRadius: 12, border: "1px solid #e8e5de", fontSize: 12, boxShadow: "0 8px 30px -12px rgba(24,23,27,0.18)" };
const TYPES = Object.keys(TYPE_LABEL) as ViolationType[];

export function Overview() {
  const { filters } = useFilters();
  const params = { start: filters.start, end: filters.end, area: filters.area };
  const summary = useQuery({ queryKey: ["stats", "summary", params], queryFn: () => api.get<Summary>("/stats/summary", params) });
  const trend = useQuery({ queryKey: ["stats", "trend", params], queryFn: () => api.get<TrendRow[]>("/stats/trend", params) });
  const hours = useQuery({
    queryKey: ["stats", "hour", params],
    queryFn: () => api.get<KeyCount[]>("/stats/breakdown", { ...params, group_by: "hour" }),
  });
  const urgent = useQuery({
    queryKey: ["incidents", "urgent", params],
    queryFn: () => api.get<Page<Incident>>("/incidents", { ...params, status: "open,acknowledged", page_size: 6 }),
  });

  if (summary.isLoading) return <Spinner />;
  if (summary.error) return <ErrorBox error={summary.error} />;
  const s = summary.data!;
  const m = s.incidents;
  const hourData = Array.from({ length: 24 }, (_, h) => ({
    hour: `${h}h`,
    count: hours.data?.find((r) => Number(r.key) === h)?.count ?? 0,
  })).filter((_, h) => h >= 5 && h <= 20);

  return (
    <>
      <PageHeader
        eyebrow="Insights · all sites"
        title="Overview"
        subtitle={`${s.videos_analyzed} videos analyzed, ${s.hours_of_video} h of footage, ${s.workers_seen} workers seen`}
      />

      <StatRow>
        <Stat label="PPE compliance" value={pct(s.compliance_rate)} hint="workers with no violation" tone={s.compliance_rate != null && s.compliance_rate < 0.8 ? "bad" : "good"} />
        <Stat label="Incidents" value={s.violations} hint={s.most_common_violation ? `most common: ${TYPE_LABEL[s.most_common_violation as ViolationType]}` : undefined} />
        <Stat label="Open, high severity" value={m.open_high} hint={`${m.by_status.open} open in total`} tone={m.open_high ? "bad" : "good"} />
        <Stat
          label="Mean time to resolve"
          value={m.mean_hours_to_resolve != null ? `${m.mean_hours_to_resolve} h` : "-"}
          hint={`false alarm rate ${pct(m.false_positive_rate)}`}
        />
      </StatRow>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Panel title="Incidents per day" className="xl:col-span-2">
          {trend.data?.length ? (
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={trend.data} margin={{ left: -20, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1efea" vertical={false} />
                <XAxis dataKey="day" tickFormatter={shortDay} fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
                <Tooltip contentStyle={TOOLTIP} labelFormatter={(d) => shortDay(String(d))} />
                <Legend iconType="circle" iconSize={7} wrapperStyle={{ fontSize: 12, color: "#7a756d", paddingTop: 8 }} />
                {TYPES.map((t) => (
                  <Area key={t} type="monotone" dataKey={t} name={TYPE_LABEL[t]} stackId="1" stroke={TYPE_COLOR[t]} fill={TYPE_COLOR[t]} fillOpacity={0.12} strokeWidth={1.5} />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <Empty>No incidents in this period.</Empty>
          )}
        </Panel>

        <Panel title="Needs attention" actions={<Link to="/incidents?status=open" className="text-xs text-slate-500 underline-offset-4 hover:text-slate-900 hover:underline">All open</Link>}>
          {urgent.data?.items.length ? (
            <ul>
              {urgent.data.items.map((i) => (
                <li key={i.id}>
                  <Link to={`/incidents/${i.id}`} className="-mx-2 flex items-center gap-3 rounded-xl px-2 py-2.5 transition-colors hover:bg-slate-50">
                    {i.snapshot_url ? <img src={i.snapshot_url} alt="" className="h-10 w-14 rounded-lg object-cover" /> : <div className="h-10 w-14 rounded-lg bg-slate-100" />}
                    <div className="min-w-0 flex-1 text-sm">
                      <TypeLabel type={i.type} />
                      <p className="mt-0.5 flex items-center gap-2 truncate text-xs text-slate-400">
                        {i.area} · {timeAgo(i.occurred_at)}
                        {i.severity === "high" && <SeverityBadge severity="high" />}
                      </p>
                    </div>
                    <StatusBadge status={i.status} compact />
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Nothing waiting. Good job.</Empty>
          )}
        </Panel>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Panel title="By area">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={s.by_area} layout="vertical" margin={{ left: 20 }}>
              <XAxis type="number" allowDecimals={false} fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="key" width={110} fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "#f8f7f4" }} />
              <Bar dataKey="count" name="Incidents" fill="#18171b" radius={[0, 6, 6, 0]} barSize={14} />
            </BarChart>
          </ResponsiveContainer>
        </Panel>
        <Panel title="By time of day">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={hourData} margin={{ left: -20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1efea" vertical={false} />
              <XAxis dataKey="hour" fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} fontSize={11} stroke="#a9a49b" tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP} cursor={{ fill: "#f8f7f4" }} />
              <Bar dataKey="count" name="Incidents" fill="#e0603f" radius={[6, 6, 0, 0]} barSize={14} />
            </BarChart>
          </ResponsiveContainer>
        </Panel>
      </div>
    </>
  );
}
