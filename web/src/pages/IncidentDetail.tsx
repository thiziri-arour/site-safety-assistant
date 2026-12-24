import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Eye, MessageSquare, RotateCcw, UserPlus, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { IncidentDetail as Detail, IncidentStatus, User } from "../api/types";
import { ErrorBox, Panel, SeverityBadge, Spinner, StatusBadge, TypeLabel } from "../components/ui";
import { useAuth } from "../lib/auth";
import { can, dateTime, pct } from "../lib/format";
import { useToast } from "../lib/toast";

const ACTION_ICON = { created: Eye, status: Check, assigned: UserPlus, comment: MessageSquare };

export function IncidentDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const video = useRef<HTMLVideoElement>(null);

  const { data: i, isLoading, error } = useQuery({ queryKey: ["incidents", "detail", id], queryFn: () => api.get<Detail>(`/incidents/${id}`) });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api.get<User[]>("/users") });

  const update = useMutation({
    mutationFn: (body: { status?: IncidentStatus; assignee_id?: number; unassign?: boolean; note?: string }) =>
      api.patch<Detail>(`/incidents/${id}`, body),
    onSuccess: (data) => {
      queryClient.setQueryData(["incidents", "detail", id], data);
      queryClient.invalidateQueries({ queryKey: ["incidents", "list"] });
      queryClient.invalidateQueries({ queryKey: ["stats"] });
      setNote("");
    },
    onError: (e) => toast({ tone: "error", title: "Update failed", text: String(e) }),
  });

  useEffect(() => {
    // jump to the moment of the incident in the annotated video
    const el = video.current;
    if (!el || !i) return;
    const seek = () => (el.currentTime = Math.max(0, i.video_time_s - 2));
    el.addEventListener("loadedmetadata", seek);
    return () => el.removeEventListener("loadedmetadata", seek);
  }, [i]);

  if (isLoading) return <Spinner />;
  if (error || !i) return <ErrorBox error={error} />;
  const manager = can(user?.role, "manager");
  const closed = i.status === "resolved" || i.status === "false_positive";

  return (
    <>
      <Link to="/incidents" className="mb-6 inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900">
        <ArrowLeft size={15} /> Incidents
      </Link>
      <div className="mb-8">
        <p className="eyebrow mb-2">Incident #{i.id} · {i.area}</p>
        <div className="flex flex-wrap items-center gap-4">
          <h1 className="text-[28px] font-medium leading-tight tracking-tight">
            <TypeLabel type={i.type} />
          </h1>
          <SeverityBadge severity={i.severity} />
          <StatusBadge status={i.status} />
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Snapshot">
            {i.snapshot_url ? (
              <img src={i.snapshot_url} alt="Incident snapshot, faces pixelated" className="w-full rounded-xl" />
            ) : (
              <p className="text-sm text-slate-500">The snapshot was deleted by the retention policy.</p>
            )}
            <p className="mt-2 text-xs text-slate-500">Faces are pixelated before the image is saved.</p>
          </Panel>
          {i.video_url && (
            <Panel title="Video">
              <video ref={video} src={i.video_url} controls className="w-full rounded-xl bg-black" />
              <p className="mt-2 text-xs text-slate-500">Starts 2 seconds before the incident ({i.video_time_s.toFixed(1)} s).</p>
            </Panel>
          )}
        </div>

        <div className="space-y-4">
          <Panel title="Details">
            <dl className="grid grid-cols-[110px_1fr] gap-y-3 text-sm">
              <dt className="text-slate-400">When</dt>
              <dd>{dateTime(i.occurred_at)}</dd>
              <dt className="text-slate-400">Area</dt>
              <dd>{i.area}</dd>
              {i.zone && (
                <>
                  <dt className="text-slate-400">Zone</dt>
                  <dd>{i.zone}</dd>
                </>
              )}
              <dt className="text-slate-400">Worker</dt>
              <dd>#{i.worker} (tracked in video {i.run_id})</dd>
              <dt className="text-slate-400">Confidence</dt>
              <dd>{pct(i.confidence)}</dd>
              <dt className="text-slate-400">Assigned to</dt>
              <dd>
                {manager ? (
                  <select
                    aria-label="Assign to"
                    className="input py-1.5"
                    value={i.assignee?.id ?? ""}
                    onChange={(e) => update.mutate(e.target.value ? { assignee_id: Number(e.target.value) } : { unassign: true })}
                  >
                    <option value="">Nobody</option>
                    {users.data?.filter((u) => u.active).map((u) => (
                      <option key={u.id} value={u.id}>{u.name}</option>
                    ))}
                  </select>
                ) : (
                  i.assignee?.name ?? "Nobody"
                )}
              </dd>
            </dl>

            {manager && (
              <div className="mt-6 flex flex-wrap gap-2 border-t border-slate-100 pt-5">
                {i.status === "open" && (
                  <button className="btn-secondary" onClick={() => update.mutate({ status: "acknowledged" })}>
                    <Eye size={15} /> Acknowledge
                  </button>
                )}
                {!closed && (
                  <>
                    <button className="btn-primary" onClick={() => update.mutate({ status: "resolved", note: note || undefined })}>
                      <Check size={15} /> Resolve
                    </button>
                    <button className="btn-secondary" onClick={() => update.mutate({ status: "false_positive", note: note || undefined })}>
                      <XCircle size={15} /> False alarm
                    </button>
                  </>
                )}
                {closed && (
                  <button className="btn-secondary" onClick={() => update.mutate({ status: "open" })}>
                    <RotateCcw size={15} /> Reopen
                  </button>
                )}
              </div>
            )}
          </Panel>

          <Panel title="Timeline">
            <ol className="relative space-y-4 before:absolute before:bottom-2 before:left-[11px] before:top-2 before:w-px before:bg-slate-100">
              {i.events.map((e) => {
                const Icon = ACTION_ICON[e.action] ?? Check;
                return (
                  <li key={e.id} className="flex gap-3 text-sm">
                    <span className="relative mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500">
                      <Icon size={12} />
                    </span>
                    <div>
                      <p>
                        <span className="font-medium text-slate-900">{e.user}</span>{" "}
                        {e.action === "comment" ? <span className="text-slate-700">: {e.detail}</span> : <span className="text-slate-600">{e.detail.replace("_", " ")}</span>}
                      </p>
                      <p className="text-xs text-slate-400">{dateTime(e.created_at)}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
            {manager && (
              <form
                className="mt-5 flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (note.trim()) update.mutate({ note });
                }}
              >
                <input className="input" placeholder="Add a note" value={note} onChange={(e) => setNote(e.target.value)} />
                <button className="btn-secondary" disabled={!note.trim()}>Add</button>
              </form>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
