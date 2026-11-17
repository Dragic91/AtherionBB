// Settings mapping between the shell's raw settings.json keys and the UI's FullSettings, and the rule which keys a
// save sends. Pure (type imports only), so engine-ts/test/settings-map.test.ts runs it under plain Node.
import type * as R from "../types";
import type { FullSettings } from "./types";

/** = types.ts EXTRA_ARGS_ALLOWED (kept local so this module has no runtime import; the test checks they match). */
export const ARGS_ALLOWED = ["-console", "-windowed", "-d3d9"] as const;

export const hh = (h: number) => `${String(h).padStart(2, "0")}:00`;
const hour = (s: string, d: number) => {
  const m = /^(\d{1,2})/.exec(s ?? "");
  const n = m ? Number(m[1]) : d;
  return n >= 0 && n <= 23 ? n : d;
};
const WINDOW_TO_UI: Record<R.Settings["launchWindowMode"], FullSettings["windowMode"]> = {
  default: "default",
  windowed: "windowed",
  fullscreen: "fullscreen",
  "windowed-fullscreen": "borderless",
};
const WINDOW_TO_RAW: Record<FullSettings["windowMode"], R.Settings["launchWindowMode"]> = {
  default: "default",
  windowed: "windowed",
  fullscreen: "fullscreen",
  borderless: "windowed-fullscreen",
};

/** Raw shell settings → the UI's FullSettings (§2.8 + QoL). */
export function toFull(s: R.Settings): FullSettings {
  return {
    ...(s as unknown as FullSettings),
    extraLaunchArgs: [...s.extraLaunchArgs],
    startWithWindows: s.startWithWindows,
    startMinimized: s.startMinimized,
    closeBehavior: s.closeBehavior,
    launchBehaviorAsked: s.launchBehaviorAsked,
    limitWhilePlayingKbps: s.bandwidthLimitWhilePlayingKbps,
    updateSchedule: { enabled: s.updateWindow.enabled, from: hh(s.updateWindow.startHour), to: hh(s.updateWindow.endHour) },
    backgroundDownloads: s.backgroundDownloads,
    autoPredownload: s.autoPredownload,
    windowMode: WINDOW_TO_UI[s.launchWindowMode] ?? "default",
    resolution: s.launchResolution,
    returnToLauncherOnExit: s.returnOnGameExit,
    fontScale: s.fontScale,
    // not available yet (stubs; dropped on save): see `connected`
    syncWtfBetweenPcs: false,
    autoUpdateAddons: false,
    feedAutoDetect: false,
  };
}

/** UI FullSettings → raw shell keys (only keys the shell knows). */
export function toRaw(f: FullSettings): Partial<R.Settings> {
  const {
    limitWhilePlayingKbps,
    updateSchedule,
    windowMode,
    resolution,
    returnToLauncherOnExit,
    syncWtfBetweenPcs: _a,
    autoUpdateAddons: _b,
    feedAutoDetect: _c,
    ...rest
  } = f;
  const out = { ...(rest as unknown as Partial<R.Settings>) };
  out.bandwidthLimitWhilePlayingKbps = limitWhilePlayingKbps;
  out.updateWindow = {
    enabled: updateSchedule.enabled,
    startHour: hour(updateSchedule.from, 2),
    endHour: hour(updateSchedule.to, 6),
  };
  out.launchWindowMode = WINDOW_TO_RAW[windowMode] ?? "default";
  out.launchResolution = resolution;
  out.returnOnGameExit = returnToLauncherOnExit;
  out.extraLaunchArgs = f.extraLaunchArgs.filter((a): a is (typeof ARGS_ALLOWED)[number] =>
    (ARGS_ALLOWED as readonly string[]).includes(a),
  );
  return out;
}

/**
 * The raw keys to send for a save: only keys the caller changed. With `base` (the snapshot an editor started
 * from), a key is sent only when `next` differs from `base` — a value the editor never touched is never written
 * back, even when `next` holds an old copy of it (P16.6: a stale `channel: "stable"` in a full settings object
 * switched PTR back to Live). Without `base`, `next` is compared with the current stored settings.
 */
export function changedKeys(current: R.Settings, next: FullSettings, base?: FullSettings): Record<string, unknown> {
  const want = toRaw(next) as unknown as Record<string, unknown>;
  const ref = (base ? toRaw(base) : current) as unknown as Record<string, unknown>;
  const cur = current as unknown as Record<string, unknown>;
  const patch: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(want)) {
    const changed = JSON.stringify(v) !== JSON.stringify(ref[k]);
    if (changed && JSON.stringify(v) !== JSON.stringify(cur[k])) patch[k] = v;
  }
  return patch;
}


/** Shell notices that "Notify me about new releases and maintenance" (`notifyOnRelease`) switches off. */
export const RELEASE_NOTICES = ["update-available", "update-scheduled"] as const;
export function noticeWanted(kind: string, notifyOnRelease: boolean): boolean {
  return notifyOnRelease || !(RELEASE_NOTICES as readonly string[]).includes(kind);
}

/** The profile a WTF backup belongs to, from its archive name `WTF-<profile>-<YYYYMMDDTHHMMSSZ>.zip`. */
export function wtfBackupProfile(name: string): "pristine" | "hd" | null {
  const m = /^WTF-(pristine|hd)-\d{8}T\d{6}Z\.zip$/.exec(name);
  return m ? (m[1] as "pristine" | "hd") : null;
}
