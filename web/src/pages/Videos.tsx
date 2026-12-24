import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useState, type DragEvent, type FormEvent } from "react";

import { api } from "../api/client";
import type { Area, Run } from "../api/types";
import { Empty, PageHeader, Panel, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { can, dateTime } from "../lib/format";
import { useToast } from "../lib/toast";
import { useDemo } from "../lib/demo";

function nowLocal() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function UploadForm({ areas }: { areas: Area[] }) {
  const [file, setFile] = useState<File | null>(null);
  const [area, setArea] = useState(areas[0]?.name ?? "");
  const [when, setWhen] = useState(nowLocal());
  const [drag, setDrag] = useState(false);
  const toast = useToast();
  const queryClient = useQueryClient();

  const upload = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("file", file!);
      form.append("area", area);
      form.append("recorded_at", when);
      return api.post<Run>("/runs", form);
    },
    onSuccess: (run) => {
      toast({ title: "Video uploaded", text: `${run.filename} is being analyzed` });
      setFile(null);
      queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
    onError: (e) => toast({ tone: "error", title: "Upload failed", text: e instanceof Error ? e.message : String(e) }),
  });

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (file && area) upload.mutate();
  };

  return (
    <Panel title="Analyze a video">
      <form onSubmit={submit} className="space-y-4">
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={drop}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed p-8 text-sm text-slate-500 transition-colors ${drag ? "border-brand-400 bg-brand-50" : "border-slate-300 hover:border-slate-400 hover:bg-slate-50"}`}
        >
          <Upload className="mb-3 text-slate-400" size={20} strokeWidth={1.75} />
          {file ? <span className="font-medium">{file.name} ({(file.size / 1e6).toFixed(1)} MB)</span> : <span>Drop a video here or click to choose (mp4, mov, avi, mkv)</span>}
          <input type="file" accept="video/*" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="area">Camera / area</label>
            <select id="area" className="input" value={area} onChange={(e) => setArea(e.target.value)}>
              {areas.map((a) => (
                <option key={a.id}>{a.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="when">Recorded at</label>
            <input id="when" type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
          </div>
        </div>
        <button className="btn-primary" disabled={!file || upload.isPending}>
          {upload.isPending ? "Uploading..." : "Upload and analyze"}
        </button>
      </form>
    </Panel>
  );
}

export function Videos() {
  const { user } = useAuth();
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api.get<Run[]>("/runs") });
  const areas = useQuery({ queryKey: ["areas"], queryFn: () => api.get<{ areas: Area[] }>("/areas") });
  const [playing, setPlaying] = useState<Run | null>(null);
  const demo = useDemo();

  return (
    <>
      <PageHeader eyebrow="Cameras" title="Videos" subtitle="Each video is tracked frame by frame. The annotated copy keeps faces pixelated; the original is deleted after analysis." />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {playing?.video_url && (
            <Panel title={`${playing.filename} - ${playing.area}`} actions={<button className="text-xs text-slate-500 hover:text-slate-900" onClick={() => setPlaying(null)}>Close</button>}>
              <video src={playing.video_url} controls autoPlay className="w-full rounded-xl bg-black" />
            </Panel>
          )}
          <div className="card overflow-x-auto">
            {runs.isLoading ? (
              <Spinner />
            ) : !runs.data?.length ? (
              <Empty>No video yet.</Empty>
            ) : (
              <table className="w-full text-sm">
                <thead className="border-b border-slate-100">
                  <tr>
                    <th className="th">Video</th>
                    <th className="th">Area</th>
                    <th className="th">Recorded</th>
                    <th className="th">Workers</th>
                    <th className="th">Incidents</th>
                    <th className="th">Speed</th>
                    <th className="th">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100/80">
                  {runs.data.map((r) => (
                    <tr key={r.id} className="transition-colors hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        {r.video_url ? (
                          <button className="font-medium hover:underline" onClick={() => setPlaying(r)}>{r.filename}</button>
                        ) : (
                          r.filename
                        )}
                        <p className="text-xs text-slate-500">{r.duration_s ? `${r.duration_s.toFixed(0)} s, ${r.frames} frames` : ""}</p>
                      </td>
                      <td className="px-4 py-3">{r.area}</td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-600">{dateTime(r.recorded_at)}</td>
                      <td className="px-4 py-3">{r.workers}</td>
                      <td className="px-4 py-3">{r.violations}</td>
                      <td className="px-4 py-3">{r.processing_fps ? `${r.processing_fps} fps` : "-"}</td>
                      <td className="px-4 py-3">
                        {r.status === "processing" ? (
                          <div className="w-28">
                            <div className="h-1 rounded-full bg-slate-100">
                              <div className="h-1 rounded-full bg-brand-500" style={{ width: `${r.progress}%` }} />
                            </div>
                            <p className="mt-1 text-xs text-slate-500">{Math.round(r.progress)}%</p>
                          </div>
                        ) : r.status === "failed" ? (
                          <span className="text-brand-600" title={r.error ?? ""}>failed</span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-xs text-slate-600"><span className={`h-1.5 w-1.5 rounded-full ${r.status === "done" ? "bg-emerald-500" : "bg-slate-300"}`} />{r.status}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
        {demo?.demo ? (
          <Panel title="Analyze a video">
            <p className="text-sm leading-relaxed text-slate-500">
              Uploads are turned off in the public demo. The videos on the left were analyzed by the same pipeline: run the project locally to analyze your own.
            </p>
          </Panel>
        ) : (
          can(user?.role, "manager") && areas.data && <UploadForm areas={areas.data.areas} />
        )}
      </div>
    </>
  );
}
