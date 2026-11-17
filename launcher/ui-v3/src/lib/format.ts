// Small formatters in the chosen UI language (see $lib/i18n). Numbers use tabular figures in CSS.
import { dt, num, t, tn } from "./i18n";

export function bytes(n: number, digits = 1): string {
  const u = t("fmt.byteUnits").split(" ");
  if (!Number.isFinite(n) || n <= 0) return `0 ${u[0]}`;
  const i = Math.min(u.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  const v = n / 1024 ** i;
  const d = i === 0 ? 0 : v >= 100 ? 0 : digits;
  return `${num(v, { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: false })} ${u[i]}`;
}
export function rate(bps: number): string {
  return t("fmt.perSecond", { v: bytes(bps) });
}
export function duration(sec: number): string {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return t("fmt.hm", { h: String(h), m: String(m) });
  if (m > 0) return t("fmt.ms", { m: String(m), s: s.toString().padStart(2, "0") });
  return t("fmt.s", { s: String(s) });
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
  if (!ts) return t("fmt.never");
  const d = Math.max(0, now - ts) / 1000;
  if (d < 45) return t("fmt.justNow");
  if (d < 3600) return t("fmt.minAgo", { n: String(Math.round(d / 60)) });
  if (d < 86400) return t("fmt.hAgo", { n: String(Math.round(d / 3600)) });
  const days = Math.round(d / 86400);
  return days === 1 ? t("fmt.yesterday") : tn("fmt.daysAgo", days);
}
export function inFuture(ts: number, now = Date.now()): string {
  const d = Math.max(0, ts - now) / 1000;
  if (d < 60) return t("fmt.s", { s: String(Math.round(d)) });
  if (d < 3600) return t("fmt.min", { m: String(Math.round(d / 60)) });
  return t("fmt.hm", { h: String(Math.floor(d / 3600)), m: String(Math.round((d % 3600) / 60)) });
}
export function date(iso: string | number): string {
  return dt(iso, { day: "numeric", month: "short", year: "numeric" });
}
export function shortDate(iso: string | number): string {
  return dt(iso, { day: "numeric", month: "short" });
}
/** Date + time (orders, offline cache, sale ends). */
export function dateTime(iso: string | number, withYear = false): string {
  return dt(iso, { day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}), hour: "2-digit", minute: "2-digit" });
}
export function int(n: number): string {
  return num(n);
}
export function cap(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}
