// Small, locale-stable formatters (en). Numbers use tabular figures in CSS.
export function bytes(n: number, digits = 1): string {
  if (!Number.isFinite(n) || n <= 0) return "0 B";
  const u = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(u.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  const v = n / 1024 ** i;
  return `${v.toFixed(i === 0 ? 0 : v >= 100 ? 0 : digits)} ${u[i]}`;
}
export function rate(bps: number): string {
  return `${bytes(bps)}/s`;
}
export function duration(sec: number): string {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min ${s.toString().padStart(2, "0")} s`;
  return `${s} s`;
}
export function clock(sec: number): string {
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return [h, m, s].map((x) => x.toString().padStart(2, "0")).join(":");
}
/** Relative time; 0 / missing = never (the engine uses 0 for "unknown", e.g. a character that never logged out). */
export function ago(ts: number, now = Date.now()): string {
  if (!ts) return "never";
  const d = Math.max(0, now - ts) / 1000;
  if (d < 45) return "just now";
  if (d < 3600) return `${Math.round(d / 60)} min ago`;
  if (d < 86400) return `${Math.round(d / 3600)} h ago`;
  const days = Math.round(d / 86400);
  return days === 1 ? "yesterday" : `${days} days ago`;
}
export function inFuture(ts: number, now = Date.now()): string {
  const d = Math.max(0, ts - now) / 1000;
  if (d < 60) return `${Math.round(d)} s`;
  if (d < 3600) return `${Math.round(d / 60)} min`;
  return `${Math.floor(d / 3600)} h ${Math.round((d % 3600) / 60)} min`;
}
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function date(iso: string | number): string {
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}
export function shortDate(iso: string | number): string {
  const d = new Date(iso);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}
export function int(n: number): string {
  return n.toLocaleString("en-US");
}
export function cap(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}
