import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { useState } from "react";

import { download } from "../api/client";
import { PageHeader, Panel } from "../components/ui";
import { isoDay } from "../lib/format";
import { useFilters } from "../lib/filters";
import { useToast } from "../lib/toast";

function lastWeek() {
  const today = new Date();
  const monday = new Date(today.getTime() - ((today.getDay() + 6) % 7) * 86400000);
  const start = new Date(monday.getTime() - 7 * 86400000);
  return { start: isoDay(start), end: isoDay(new Date(monday.getTime() - 86400000)) };
}

export function Reports() {
  const { filters } = useFilters();
  const [range, setRange] = useState(lastWeek());
  const [busy, setBusy] = useState("");
  const toast = useToast();

  const run = async (kind: string, fn: () => Promise<void>) => {
    setBusy(kind);
    try {
      await fn();
    } catch (e) {
      toast({ tone: "error", title: "Download failed", text: String(e) });
    } finally {
      setBusy("");
    }
  };

  return (
    <>
      <PageHeader eyebrow="Share" title="Reports" subtitle="For site meetings, the client and the safety audit." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Weekly safety report (PDF)">
          <p className="mb-4 text-sm text-slate-600">
            KPIs, charts by type, area and day, the latest incidents with their snapshots, and actions for next week based on the site rules.
          </p>
          <div className="mb-4 grid grid-cols-2 gap-3">
            <div>
              <label className="label" htmlFor="r-start">From</label>
              <input id="r-start" type="date" className="input" value={range.start} onChange={(e) => setRange({ ...range, start: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="r-end">To</label>
              <input id="r-end" type="date" className="input" value={range.end} onChange={(e) => setRange({ ...range, end: e.target.value })} />
            </div>
          </div>
          <button className="btn-primary" disabled={busy === "pdf"} onClick={() => run("pdf", () => download("/report", range, `safety_report_${range.start}.pdf`))}>
            <FileText size={16} /> {busy === "pdf" ? "Building..." : "Download PDF"}
          </button>
        </Panel>

        <Panel title="Incident export (CSV)">
          <p className="mb-4 text-sm text-slate-600">
            Every incident of the period selected at the top ({filters.start} to {filters.end}{filters.area ? `, ${filters.area}` : ""}), with status, assignee and resolution time. Opens in Excel or Power BI.
          </p>
          <button
            className="btn-secondary"
            disabled={busy === "csv"}
            onClick={() => run("csv", () => download("/incidents/export.csv", { start: filters.start, end: filters.end, area: filters.area }, "incidents.csv"))}
          >
            <FileSpreadsheet size={16} /> <Download size={14} /> Download CSV
          </button>
        </Panel>
      </div>
    </>
  );
}
