import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Undo2 } from "lucide-react";
import { useState, type MouseEvent } from "react";

import { api } from "../api/client";
import type { Area, Zone } from "../api/types";
import { PageHeader, Panel, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { can } from "../lib/format";
import { useToast } from "../lib/toast";

// click on the camera image to place points; points are stored relative to the frame (0..1)
export function ZoneEditor({ preview, zones, onChange, editable }: { preview: string | null; zones: Zone[]; onChange: (z: Zone[]) => void; editable: boolean }) {
  const [draft, setDraft] = useState<[number, number][]>([]);
  const [name, setName] = useState("");

  const click = (e: MouseEvent<SVGSVGElement>) => {
    if (!editable) return;
    const box = e.currentTarget.getBoundingClientRect();
    const x = Math.round(((e.clientX - box.left) / box.width) * 1000) / 1000;
    const y = Math.round(((e.clientY - box.top) / box.height) * 1000) / 1000;
    setDraft((d) => [...d, [x, y]]);
  };
  const finish = () => {
    if (draft.length < 3 || !name.trim()) return;
    onChange([...zones, { name: name.trim(), polygon: draft }]);
    setDraft([]);
    setName("");
  };
  const points = (poly: [number, number][]) => poly.map(([x, y]) => `${x * 100},${y * 56.25}`).join(" ");

  return (
    <div>
      <div className="relative overflow-hidden rounded-xl bg-slate-800" style={{ aspectRatio: "16 / 9" }}>
        {preview ? <img src={preview} alt="Camera view" className="absolute inset-0 h-full w-full object-fill" /> : <p className="absolute inset-0 flex items-center justify-center text-sm text-slate-400">No camera image yet: analyze a video for this area first</p>}
        <svg viewBox="0 0 100 56.25" preserveAspectRatio="none" className={`absolute inset-0 h-full w-full ${editable ? "cursor-crosshair" : ""}`} onClick={click}>
          {zones.map((z) => (
            <polygon key={z.name} points={points(z.polygon)} fill="rgba(224,96,63,0.25)" stroke="#e0603f" strokeWidth={0.4} />
          ))}
          {draft.length > 0 && <polyline points={points(draft)} fill="rgba(111,99,201,0.22)" stroke="#6f63c9" strokeWidth={0.4} strokeDasharray="1 0.6" />}
          {draft.map(([x, y], n) => (
            <circle key={n} cx={x * 100} cy={y * 56.25} r={0.8} fill="#6f63c9" />
          ))}
        </svg>
      </div>
      {editable && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <input className="input w-56" placeholder="Zone name, e.g. Under the crane" value={name} onChange={(e) => setName(e.target.value)} />
          <button className="btn-secondary" onClick={finish} disabled={draft.length < 3 || !name.trim()}>
            <Plus size={15} /> Add zone ({draft.length} points)
          </button>
          {draft.length > 0 && (
            <button className="btn-secondary" onClick={() => setDraft((d) => d.slice(0, -1))}>
              <Undo2 size={15} /> Undo point
            </button>
          )}
          <span className="text-xs text-slate-500">Click on the image to place at least 3 points.</span>
        </div>
      )}
      <ul className="mt-3 space-y-1">
        {zones.map((z, n) => (
          <li key={z.name} className="flex items-center justify-between rounded-xl border border-brand-100 bg-brand-50/60 px-3 py-2 text-sm">
            <span>{z.name} <span className="text-xs text-slate-500">({z.polygon.length} points)</span></span>
            {editable && (
              <button aria-label={`Delete zone ${z.name}`} className="text-slate-400 hover:text-brand-600" onClick={() => onChange(zones.filter((_, i) => i !== n))}>
                <Trash2 size={15} />
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function AreaCard({ area, editable }: { area: Area; editable: boolean }) {
  const [zones, setZones] = useState(area.danger_zones);
  const [description, setDescription] = useState(area.description);
  const toast = useToast();
  const queryClient = useQueryClient();
  const dirty = JSON.stringify(zones) !== JSON.stringify(area.danger_zones) || description !== area.description;

  const save = useMutation({
    mutationFn: () => api.put<Area>(`/areas/${area.id}`, { name: area.name, description, danger_zones: zones }),
    onSuccess: () => {
      toast({ tone: "success", title: `${area.name} saved`, text: "New videos will use these zones." });
      queryClient.invalidateQueries({ queryKey: ["areas"] });
    },
    onError: (e) => toast({ tone: "error", title: "Save failed", text: String(e) }),
  });

  return (
    <Panel
      title={area.name}
      actions={<span className="text-xs text-slate-500">{area.incidents} incidents</span>}
    >
      {editable ? (
        <input className="input mb-3" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Description" aria-label="Description" />
      ) : (
        <p className="mb-3 text-sm text-slate-500">{area.description}</p>
      )}
      <ZoneEditor preview={area.preview_url} zones={zones} onChange={setZones} editable={editable} />
      {editable && dirty && (
        <div className="mt-3 flex gap-2">
          <button className="btn-primary" onClick={() => save.mutate()} disabled={save.isPending}>Save changes</button>
          <button className="btn-secondary" onClick={() => { setZones(area.danger_zones); setDescription(area.description); }}>Cancel</button>
        </div>
      )}
    </Panel>
  );
}

export function Areas() {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["areas"], queryFn: () => api.get<{ areas: Area[] }>("/areas") });
  const [newName, setNewName] = useState("");
  const admin = can(user?.role, "admin");

  const create = useMutation({
    mutationFn: () => api.post<Area>("/areas", { name: newName, description: "", danger_zones: [] }),
    onSuccess: () => {
      setNewName("");
      queryClient.invalidateQueries({ queryKey: ["areas"] });
    },
    onError: (e) => toast({ tone: "error", title: "Could not create the area", text: String(e) }),
  });

  if (isLoading) return <Spinner />;
  return (
    <>
      <PageHeader
        eyebrow="Setup"
        title="Areas & danger zones"
        subtitle="One area per camera. A worker whose feet are inside a danger zone raises a high severity incident."
        actions={
          admin && (
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newName.trim()) create.mutate(); }}>
              <input className="input w-48" placeholder="New area name" value={newName} onChange={(e) => setNewName(e.target.value)} />
              <button className="btn-primary"><Plus size={16} /> Add area</button>
            </form>
          )
        }
      />
      <div className="grid gap-6 xl:grid-cols-2">
        {data?.areas.map((a) => <AreaCard key={`${a.id}-${JSON.stringify(a.danger_zones)}`} area={a} editable={admin} />)}
      </div>
    </>
  );
}
