// shapes returned by the FastAPI backend (app/api.py)

export type Role = "viewer" | "manager" | "admin";
export type ViolationType = "no_helmet" | "no_vest" | "danger_zone";
export type Severity = "medium" | "high";
export type IncidentStatus = "open" | "acknowledged" | "resolved" | "false_positive";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  active: boolean;
  created_at: string;
  last_login: string | null;
}

export interface Incident {
  id: number;
  run_id: number;
  worker: number;
  type: ViolationType;
  label: string;
  area: string;
  zone: string | null;
  occurred_at: string;
  video_time_s: number;
  confidence: number;
  snapshot: string | null;
  snapshot_url: string | null;
  severity: Severity;
  status: IncidentStatus;
  assignee: { id: number; name: string } | null;
  updated_at: string | null;
  resolved_at: string | null;
}

export interface IncidentEvent {
  id: number;
  action: "created" | "status" | "assigned" | "comment";
  detail: string;
  user: string;
  created_at: string;
}

export interface IncidentDetail extends Incident {
  video_url: string | null;
  events: IncidentEvent[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface KeyCount {
  key: string;
  count: number;
}

export interface Summary {
  videos_analyzed: number;
  hours_of_video: number;
  workers_seen: number;
  violations: number;
  workers_with_violation: number;
  compliance_rate: number | null;
  by_type: KeyCount[];
  by_area: KeyCount[];
  worst_area: string | null;
  most_common_violation: string | null;
  incidents: {
    total: number;
    by_status: Record<IncidentStatus, number>;
    open_high: number;
    false_positive_rate: number | null;
    mean_hours_to_resolve: number | null;
  };
}

export type TrendRow = { day: string } & Record<ViolationType, number>;

export interface Zone {
  name: string;
  polygon: [number, number][];
}

export interface Area {
  id: number;
  name: string;
  description: string;
  danger_zones: Zone[];
  preview_url: string | null;
  incidents: number;
}

export interface Run {
  id: number;
  filename: string;
  area: string;
  recorded_at: string;
  status: "queued" | "processing" | "done" | "failed";
  progress: number;
  error: string | null;
  frames: number;
  duration_s: number;
  processing_fps: number;
  workers: number;
  violations: number;
  video_url: string | null;
}

export interface AgentStep {
  tool: string;
  args: Record<string, unknown>;
  result: unknown;
}

export interface AgentAnswer {
  answer: string;
  steps: AgentStep[];
}

export interface Settings {
  blur_faces: boolean;
  keep_raw_video: boolean;
  retention_days: number;
  alert_min_severity: Severity;
  alert_cooldown_min: number;
  alert_webhook_url: string;
  alert_emails: string;
}

export interface AlertRow {
  id: number;
  channel: "webhook" | "email" | "in_app";
  status: "sent" | "failed" | "pending";
  error: string | null;
  created_at: string;
  incident_id: number;
  type: ViolationType;
  area: string;
  severity: Severity;
}

export interface AuditRow {
  id: number;
  action: string;
  detail: string;
  user: string | null;
  created_at: string;
}
