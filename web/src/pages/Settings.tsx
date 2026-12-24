import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useEffect, useState, type FormEvent } from "react";

import { api } from "../api/client";
import type { AlertRow, AuditRow, Role, Settings as SiteSettings, User } from "../api/types";
import { Empty, PageHeader, Panel, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { can, dateTime, ROLE_LABEL, TYPE_LABEL } from "../lib/format";
import { useToast } from "../lib/toast";

function SiteSettingsForm() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: () => api.get<SiteSettings>("/settings") });
  const [form, setForm] = useState<SiteSettings | null>(null);
  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const save = useMutation({
    mutationFn: (values: SiteSettings) => api.put<SiteSettings>("/settings", values),
    onSuccess: (values) => {
      queryClient.setQueryData(["settings"], values);
      toast({ tone: "success", title: "Settings saved" });
    },
    onError: (e) => toast({ tone: "error", title: "Not saved", text: e instanceof Error ? e.message : String(e) }),
  });
  const test = useMutation({
    mutationFn: () => api.post("/settings/test-webhook", { url: form?.alert_webhook_url }),
    onSuccess: () => toast({ tone: "success", title: "Test alert sent" }),
    onError: (e) => toast({ tone: "error", title: "Webhook failed", text: e instanceof Error ? e.message : String(e) }),
  });
  const retention = useMutation({
    mutationFn: () => api.post<{ removed: number }>("/settings/retention/run"),
    onSuccess: (r) => toast({ title: "Retention applied", text: `${r.removed} file(s) deleted` }),
  });

  if (!form) return <Spinner />;
  const set = <K extends keyof SiteSettings>(key: K, value: SiteSettings[K]) => setForm({ ...form, [key]: value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(form);
  };

  return (
    <form onSubmit={submit} className="grid gap-6 lg:grid-cols-2">
      <Panel title="Privacy (GDPR)">
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 accent-slate-900" checked={form.blur_faces} onChange={(e) => set("blur_faces", e.target.checked)} />
          <span>
            <b>Pixelate faces</b> on every snapshot and video, before anything is saved. Helmets stay visible.
          </span>
        </label>
        <label className="mt-3 flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 accent-slate-900" checked={form.keep_raw_video} onChange={(e) => set("keep_raw_video", e.target.checked)} />
          <span>
            <b>Keep the original video</b> after analysis. Off: only the pixelated copy is kept.
          </span>
        </label>
        <div className="mt-4">
          <label className="label" htmlFor="retention">Delete images and videos after (days)</label>
          <div className="flex gap-2">
            <input id="retention" type="number" min={1} max={3650} className="input w-32" value={form.retention_days} onChange={(e) => set("retention_days", Number(e.target.value))} />
            <button type="button" className="btn-secondary" onClick={() => retention.mutate()}>Apply now</button>
          </div>
          <p className="mt-1 text-xs text-slate-500">Incidents and numbers are kept, only the images are deleted.</p>
        </div>
      </Panel>

      <Panel title="Alerts">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label" htmlFor="sev">Send alerts for</label>
            <select id="sev" className="input" value={form.alert_min_severity} onChange={(e) => set("alert_min_severity", e.target.value as SiteSettings["alert_min_severity"])}>
              <option value="high">High severity only</option>
              <option value="medium">Every incident</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="cool">Cooldown (minutes)</label>
            <input id="cool" type="number" min={0} className="input" value={form.alert_cooldown_min} onChange={(e) => set("alert_cooldown_min", Number(e.target.value))} />
          </div>
        </div>
        <p className="mt-1 text-xs text-slate-500">Max one alert per area and type during the cooldown, to avoid alert fatigue.</p>
        <label className="label mt-4" htmlFor="hook">Teams / Slack webhook URL</label>
        <div className="flex gap-2">
          <input id="hook" className="input" placeholder="https://..." value={form.alert_webhook_url} onChange={(e) => set("alert_webhook_url", e.target.value)} />
          <button type="button" className="btn-secondary" disabled={!form.alert_webhook_url} onClick={() => test.mutate()}>Test</button>
        </div>
        <label className="label mt-4" htmlFor="emails">Email recipients</label>
        <input id="emails" className="input" placeholder="hse@company.com, site.manager@company.com" value={form.alert_emails} onChange={(e) => set("alert_emails", e.target.value)} />
        <p className="mt-1 text-xs text-slate-500">Needs the SMTP settings in the server .env file.</p>
      </Panel>

      <div className="lg:col-span-2">
        <button className="btn-primary" disabled={save.isPending}>Save settings</button>
      </div>
    </form>
  );
}

function Users() {
  const { user: me } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: ["users"], queryFn: () => api.get<User[]>("/users") });
  const [form, setForm] = useState({ email: "", name: "", role: "viewer" as Role, password: "" });

  const onError = (e: unknown) => toast({ tone: "error", title: "Not saved", text: e instanceof Error ? e.message : String(e) });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["users"] });
  const create = useMutation({
    mutationFn: () => api.post<User>("/users", form),
    onSuccess: (u) => {
      toast({ tone: "success", title: `${u.name} can now sign in` });
      setForm({ email: "", name: "", role: "viewer", password: "" });
      refresh();
    },
    onError,
  });
  const update = useMutation({
    mutationFn: ({ id, ...body }: { id: number; role?: Role; active?: boolean }) => api.patch<User>(`/users/${id}`, body),
    onSuccess: refresh,
    onError,
  });

  return (
    <div className="grid gap-6 xl:grid-cols-3">
      <div className="card overflow-x-auto xl:col-span-2">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-100">
            <tr>
              <th className="th">Name</th>
              <th className="th">Role</th>
              <th className="th">Last sign in</th>
              <th className="th">Access</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100/80">
            {data?.map((u) => (
              <tr key={u.id} className={clsx(!u.active && "opacity-50")}>
                <td className="px-4 py-3">
                  <p className="font-medium">{u.name}</p>
                  <p className="text-xs text-slate-500">{u.email}</p>
                </td>
                <td className="px-4 py-3">
                  <select aria-label={`Role of ${u.name}`} className="input w-auto py-1" value={u.role} onChange={(e) => update.mutate({ id: u.id, role: e.target.value as Role })}>
                    {(["viewer", "manager", "admin"] as Role[]).map((r) => (
                      <option key={r} value={r}>{ROLE_LABEL[r]}</option>
                    ))}
                  </select>
                </td>
                <td className="px-4 py-3">{dateTime(u.last_login)}</td>
                <td className="px-4 py-3">
                  {u.id !== me?.id && (
                    <button className="text-xs font-medium text-slate-600 hover:underline" onClick={() => update.mutate({ id: u.id, active: !u.active })}>
                      {u.active ? "Disable" : "Enable"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Panel title="Invite a team member">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
          <input className="input" placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required aria-label="Name" />
          <input className="input" type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required aria-label="Email" />
          <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} aria-label="Role">
            <option value="viewer">Viewer: reads dashboards and incidents</option>
            <option value="manager">Safety manager: handles incidents, uploads videos</option>
            <option value="admin">Admin: users, areas, settings</option>
          </select>
          <input className="input" type="password" placeholder="Temporary password (8+ characters)" minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required aria-label="Temporary password" />
          <button className="btn-primary w-full" disabled={create.isPending}>Create account</button>
        </form>
      </Panel>
    </div>
  );
}

function Alerts() {
  const { data, isLoading } = useQuery({ queryKey: ["alerts"], queryFn: () => api.get<AlertRow[]>("/alerts") });
  if (isLoading) return <Spinner />;
  if (!data?.length) return <Empty>No alert sent yet.</Empty>;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-100">
          <tr>
            <th className="th">When</th>
            <th className="th">Incident</th>
            <th className="th">Channel</th>
            <th className="th">Result</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100/80">
          {data.map((a) => (
            <tr key={a.id}>
              <td className="whitespace-nowrap px-4 py-3 text-slate-600">{dateTime(a.created_at)}</td>
              <td className="px-4 py-3">
                <a href={`/incidents/${a.incident_id}`} className="hover:underline">#{a.incident_id} {TYPE_LABEL[a.type]} - {a.area}</a>
              </td>
              <td className="px-4 py-3">{a.channel === "in_app" ? "website" : a.channel}</td>
              <td className={clsx("px-4 py-3", a.status === "failed" && "text-brand-600")}>{a.status}{a.error ? `: ${a.error}` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Audit() {
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["audit", page],
    queryFn: () => api.get<{ total: number; items: AuditRow[] }>("/audit", { page, page_size: 25 }),
  });
  if (isLoading) return <Spinner />;
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / 25));
  return (
    <>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-100">
            <tr>
              <th className="th">When</th>
              <th className="th">Who</th>
              <th className="th">Action</th>
              <th className="th">Detail</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100/80">
            {data?.items.map((r) => (
              <tr key={r.id}>
                <td className="whitespace-nowrap px-4 py-3 text-slate-600">{dateTime(r.created_at)}</td>
                <td className="px-4 py-3">{r.user ?? "-"}</td>
                <td className="px-3 py-2 font-mono text-xs">{r.action}</td>
                <td className="px-3 py-2 text-slate-600">{r.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex items-center justify-end gap-2 text-sm">
        <button className="btn-secondary py-1" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        Page {page} of {pages}
        <button className="btn-secondary py-1" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </>
  );
}

function Account() {
  const toast = useToast();
  const [form, setForm] = useState({ current: "", new: "" });
  const change = useMutation({
    mutationFn: () => api.post("/auth/password", form),
    onSuccess: () => {
      toast({ tone: "success", title: "Password changed" });
      setForm({ current: "", new: "" });
    },
    onError: (e) => toast({ tone: "error", title: "Not changed", text: e instanceof Error ? e.message : String(e) }),
  });
  return (
    <Panel title="Change my password" className="max-w-md">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
        <input className="input" type="password" placeholder="Current password" autoComplete="current-password" value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} aria-label="Current password" required />
        <input className="input" type="password" placeholder="New password (8+ characters)" autoComplete="new-password" minLength={8} value={form.new} onChange={(e) => setForm({ ...form, new: e.target.value })} aria-label="New password" required />
        <button className="btn-primary">Change password</button>
      </form>
    </Panel>
  );
}

export function Settings() {
  const { user } = useAuth();
  const tabs = [
    { key: "account", label: "My account", show: true },
    { key: "site", label: "Privacy & alerts", show: can(user?.role, "admin") },
    { key: "users", label: "Team", show: can(user?.role, "admin") },
    { key: "alerts", label: "Alert history", show: can(user?.role, "manager") },
    { key: "audit", label: "Audit log", show: can(user?.role, "admin") },
  ].filter((t) => t.show);
  const [tab, setTab] = useState(tabs.length > 1 ? tabs[1].key : "account");

  return (
    <>
      <PageHeader eyebrow="Admin" title="Settings" />
      <div className="mb-8 flex gap-6 border-b border-slate-200/80">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={clsx("-mb-px border-b pb-3 text-[13px] transition-colors", tab === t.key ? "border-slate-900 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-900")}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "account" && <Account />}
      {tab === "site" && <SiteSettingsForm />}
      {tab === "users" && <Users />}
      {tab === "alerts" && <Alerts />}
      {tab === "audit" && <Audit />}
    </>
  );
}
