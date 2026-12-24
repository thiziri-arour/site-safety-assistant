import type { IncidentStatus, Role, Severity, ViolationType } from "../api/types";

export const TYPE_LABEL: Record<ViolationType, string> = {
  no_helmet: "No helmet",
  no_vest: "No vest",
  danger_zone: "Danger zone",
};

// same colors everywhere: charts, badges, live feed
export const TYPE_COLOR: Record<ViolationType, string> = {
  no_helmet: "#e0603f",
  no_vest: "#d9a441",
  danger_zone: "#6f63c9",
};

export const STATUS_LABEL: Record<IncidentStatus, string> = {
  open: "Open",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
  false_positive: "False alarm",
};

// status shows as a small colored dot next to the label
export const STATUS_STYLE: Record<IncidentStatus, string> = {
  open: "bg-brand-500",
  acknowledged: "bg-amber-400",
  resolved: "bg-emerald-500",
  false_positive: "bg-slate-300",
};

export const SEVERITY_STYLE: Record<Severity, string> = {
  high: "border-brand-200 bg-brand-50 text-brand-700",
  medium: "border-slate-200 bg-slate-50 text-slate-600",
};

export const ROLE_LABEL: Record<Role, string> = { admin: "Admin", manager: "Safety manager", viewer: "Viewer" };

export const can = (role: Role | undefined, needed: Role) => {
  const order: Role[] = ["viewer", "manager", "admin"];
  return role !== undefined && order.indexOf(role) >= order.indexOf(needed);
};

export function dateTime(iso: string | null | undefined) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function shortDay(iso: string) {
  return new Date(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}

export function timeAgo(iso: string) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

export const pct = (value: number | null | undefined) => (value == null ? "-" : `${Math.round(value * 100)}%`);

export function isoDay(date: Date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}
