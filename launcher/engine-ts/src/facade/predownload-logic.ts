// Pre-download (LAUNCHER.md §3.13): the game page's view of an upcoming scheduled release, derived from the
// check result (`scheduled`) and the shell snapshot (`predownload`). Pure; unit-tested in engine-ts/test/.
import type { PredownloadSnapshot, Progress as RawProgress, ScheduledInfo } from "../types";

/** available: offered, nothing downloaded · downloading · paused (partly downloaded, or stopped for an update)
 *  · ready: everything downloaded, waiting for go-live · error: the last attempt failed. */
export type PredownloadPhase = "available" | "downloading" | "paused" | "ready" | "error";

export interface PredownloadState {
  version: string;
  /** Go-live, epoch ms (shown in local time). */
  goLiveAt: number;
  phase: PredownloadPhase;
  /** Bytes the release takes from the feed. */
  bytesTotal: number;
  /** Of those, on disk now (live during a download). */
  bytesDone: number;
  rateBps: number;
  etaSec: number;
  /** Why it stopped (`paused`, `update`, an error code) and the message, for "paused" / "error". */
  reason: string | null;
  message: string | null;
  notes: string;
}

export function derivePredownload(
  sched: ScheduledInfo | null | undefined,
  snap: PredownloadSnapshot | null | undefined,
  liveProgress: RawProgress | null | undefined,
  profile: string,
): PredownloadState | null {
  if (!sched) return null;
  const goLiveAt = Date.parse(sched.goLive);
  if (!Number.isFinite(goLiveAt)) return null;
  const running = snap?.op?.profile === profile;
  const stopped = snap?.stopped && snap.stopped.profile === profile ? snap.stopped : null;
  const p = running ? (liveProgress ?? snap?.progress ?? null) : null;
  let bytesDone = Math.min(sched.bytesPresent, sched.bytesTotal);
  if (p && p.phase === "downloading" && p.bytesTotal > 0) {
    // the download's total is what was still missing when it started
    bytesDone = Math.min(sched.bytesTotal, Math.max(0, sched.bytesTotal - p.bytesTotal) + p.bytesDone);
  }
  let phase: PredownloadPhase;
  if (sched.complete && !running) phase = "ready";
  else if (running) phase = "downloading";
  else if (stopped && stopped.reason !== "paused" && stopped.reason !== "update") phase = "error";
  else if (stopped || bytesDone > 0) phase = "paused";
  else phase = "available";
  if (phase === "ready") bytesDone = sched.bytesTotal;
  return {
    version: sched.version,
    goLiveAt,
    phase,
    bytesTotal: sched.bytesTotal,
    bytesDone,
    rateBps: p?.rateBps ?? 0,
    etaSec: p?.etaSec ?? 0,
    reason: stopped?.reason ?? null,
    message: stopped?.message || null,
    notes: sched.notes,
  };
}

/** Time left until go-live, split for a countdown; `done` once it has passed. */
export function goLiveCountdown(goLiveAt: number, now: number): { done: boolean; days: number; hours: number; minutes: number; seconds: number } {
  let s = Math.max(0, Math.floor((goLiveAt - now) / 1000));
  const days = Math.floor(s / 86400);
  s -= days * 86400;
  const hours = Math.floor(s / 3600);
  s -= hours * 3600;
  const minutes = Math.floor(s / 60);
  return { done: goLiveAt <= now, days, hours, minutes, seconds: s - minutes * 60 };
}

/** Percent 0-100 of a pre-download (0 when nothing is needed). */
export function predownloadPct(p: Pick<PredownloadState, "bytesDone" | "bytesTotal" | "phase">): number {
  if (p.phase === "ready") return 100;
  if (p.bytesTotal <= 0) return 0;
  return Math.min(100, Math.floor((p.bytesDone / p.bytesTotal) * 100));
}
