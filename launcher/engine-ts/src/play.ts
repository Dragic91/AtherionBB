// Play-button state machine (LAUNCHER.md §2.6) derived from the engine stores, plus the one
// action a Play button needs. A UI renders `playState` and calls `playAction()` on click.
import { derived, writable, type Readable } from "svelte/store";
import { asError, client, engine } from "./api";
import { lastError, progress, refresh, settings, snapshot } from "./stores";
import type { CheckResult, CommandError, ProfileId } from "./types";

export type PlayStateId =
  | "NoProfile"
  | "Checking"
  | "UpdateAvailable"
  | "Updating"
  | "Paused"
  | "Ready"
  | "Launching"
  | "GameRunning"
  | "Blocked"
  | "Error";

export interface PlayState {
  id: PlayStateId;
  label: string;
  /** 0..1 while updating */
  fraction: number;
  detail: string;
  profile: ProfileId;
  error?: CommandError;
}

/** Last check result for the active profile (`checkNow()` refreshes it). */
export const check = writable<CheckResult | null>(null);
const checking = writable(false);
const launching = writable(false);

const BLOCKING = new Set(["login_required", "launcher_update_required", "no_feed", "repair_needed", "game_running"]);

export function fmtBytes(n: number): string {
  if (n >= 1 << 30) return `${(n / (1 << 30)).toFixed(1)} GB`;
  if (n >= 1 << 20) return `${(n / (1 << 20)).toFixed(0)} MB`;
  if (n >= 1 << 10) return `${(n / (1 << 10)).toFixed(0)} KB`;
  return `${n} B`;
}

export const playState: Readable<PlayState> = derived(
  [settings, snapshot, progress, check, checking, launching, lastError],
  ([$s, $snap, $p, $c, $checking, $launching, $err]) => {
    const profile = ($s?.activeProfile ?? "pristine") as ProfileId;
    const base = { profile, fraction: 0, detail: "" };
    if (!$s || !$s.profiles[profile]) return { ...base, id: "NoProfile", label: "Set up" } as PlayState;
    if ($snap?.game) return { ...base, id: "GameRunning", label: "Running", detail: `pid ${$snap.game.pid}` } as PlayState;
    if ($launching) return { ...base, id: "Launching", label: "Starting…" } as PlayState;
    if ($snap?.op) {
      const f = $p && $p.bytesTotal > 0 ? $p.bytesDone / $p.bytesTotal : 0;
      const detail = $p
        ? `${$p.phase} · ${fmtBytes($p.bytesDone)} / ${fmtBytes($p.bytesTotal)} · ${fmtBytes($p.rateBps)}/s` +
          ($p.etaSec != null ? ` · ${$p.etaSec} s left` : "")
        : $snap.op.phase;
      return { ...base, id: "Updating", label: "Pause", fraction: f, detail } as PlayState;
    }
    if ($snap?.resumable) return { ...base, id: "Paused", label: "Resume", detail: $err?.message ?? "" } as PlayState;
    if ($err && BLOCKING.has($err.code)) return { ...base, id: "Blocked", label: $err.message, error: $err } as PlayState;
    if ($err) return { ...base, id: "Error", label: "Retry", detail: $err.message, error: $err } as PlayState;
    if ($checking) return { ...base, id: "Checking", label: "Checking…" } as PlayState;
    if ($c?.needsUpdate)
      return {
        ...base,
        id: "UpdateAvailable",
        label: `Update (${fmtBytes($c.downloadBytes)})`,
        detail: `${$c.release.version}`,
      } as PlayState;
    return { ...base, id: "Ready", label: "Play", detail: $c ? `v${$c.release.version}` : "" } as PlayState;
  },
);

export async function checkNow(profile?: ProfileId): Promise<CheckResult | null> {
  checking.set(true);
  try {
    const c = await engine.check(profile);
    check.set(c);
    lastError.set(null);
    return c;
  } catch (e) {
    lastError.set(asError(e));
    return null;
  } finally {
    checking.set(false);
  }
}

/** What a click on the Play button does in each state. "NoProfile" is the UI's job (wizard). */
export async function playAction(state: PlayState): Promise<void> {
  try {
    switch (state.id) {
      case "UpdateAvailable":
        await engine.update(state.profile);
        break;
      case "Updating":
        await engine.pause();
        break;
      case "Paused":
        await engine.resume();
        break;
      case "Error":
        lastError.set(null);
        await checkNow(state.profile);
        break;
      case "Ready": {
        launching.set(true);
        try {
          await client.play(state.profile);
        } finally {
          launching.set(false);
        }
        check.set(null);
        break;
      }
      default:
        return;
    }
  } catch (e) {
    lastError.set(asError(e));
  }
  await refresh();
}
