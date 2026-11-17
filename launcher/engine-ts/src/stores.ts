// Svelte stores fed by the shell's events (`engine-progress`, `engine-state`, `game-state`,
// `notice`) plus a periodic `engine_state` snapshot. Works with Svelte 4 and 5 (`$store` syntax
// or `.subscribe`). Call `startEngine()` once at app start; it returns a stop function.
import { derived, get, writable, type Readable } from "svelte/store";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import { app, asError, engine, inTauri } from "./api";
import type {
  Bootstrap,
  CommandError,
  EngineEvent,
  EngineSnapshot,
  GameEvent,
  GameExit,
  Notice,
  OpResult,
  PredownloadEvent,
  ProfileId,
  Progress,
  Settings,
} from "./types";

export const bootstrapInfo = writable<Bootstrap | null>(null);
export const settings = writable<Settings | null>(null);
export const snapshot = writable<EngineSnapshot | null>(null);
export const progress = writable<Progress | null>(null);
/** Pre-download progress (`predownload-progress`), separate from the update's. */
export const predownloadProgress = writable<Progress | null>(null);
/** Last `predownload-state` event (the facade re-checks on it). */
export const predownloadEvent = writable<PredownloadEvent | null>(null);
export const lastResult = writable<OpResult | null>(null);
export const lastError = writable<CommandError | null>(null);
export const lastExit = writable<GameExit | null>(null);
/** Newest first, capped at 50. */
export const notices = writable<(Notice & { at: number })[]>([]);

export const activeProfile: Readable<ProfileId> = derived(settings, ($s) => $s?.activeProfile ?? "pristine");

/** Store the patch, refresh the `settings` store with the sanitised result. */
export async function saveSettings(patch: Partial<Settings>, reason?: string): Promise<Settings> {
  const s = await app.settingsSave(patch, reason);
  settings.set(s);
  return s;
}

export async function refresh(): Promise<void> {
  if (!inTauri) return;
  try {
    const snap = await engine.state();
    snapshot.set(snap);
    if (snap.progress && snap.op) progress.set(snap.progress);
    predownloadProgress.set(snap.predownload?.op ? (snap.predownload.progress ?? null) : null);
  } catch (e) {
    lastError.set(asError(e));
  }
}

/** Subscribe to every shell event and poll the snapshot every `pollMs` (default 2 s). */
export async function startEngine(pollMs = 2000): Promise<() => void> {
  if (!inTauri) return () => {};
  const b = await app.bootstrap();
  bootstrapInfo.set(b);
  settings.set(b.settings);
  const un: UnlistenFn[] = [];
  un.push(await listen<Progress>("engine-progress", (e) => progress.set(e.payload)));
  un.push(
    await listen<EngineEvent>("engine-state", (e) => {
      const p = e.payload;
      if (p.event === "started") {
        lastError.set(null);
        progress.set(null);
      } else if (p.event === "finished") {
        lastResult.set(p.result);
        progress.set(null);
      } else if (p.event === "failed") {
        lastError.set(p.error);
      }
      void refresh();
    }),
  );
  un.push(await listen<Progress>("predownload-progress", (e) => predownloadProgress.set(e.payload)));
  un.push(
    await listen<PredownloadEvent>("predownload-state", (e) => {
      predownloadEvent.set(e.payload);
      if (e.payload.event !== "started") predownloadProgress.set(null);
      void refresh();
    }),
  );
  un.push(
    await listen<GameEvent>("game-state", (e) => {
      if (e.payload.state === "exited") lastExit.set(e.payload.exit);
      void refresh();
    }),
  );
  // tray "Profile" switch (and any other shell-side settings change)
  un.push(await listen<Settings>("settings-changed", (e) => settings.set(e.payload)));
  un.push(
    await listen<Notice>("notice", (e) =>
      notices.update((n) => [{ ...e.payload, at: Date.now() }, ...n].slice(0, 50)),
    ),
  );
  await refresh();
  const t = setInterval(refresh, pollMs);
  return () => {
    clearInterval(t);
    un.forEach((f) => f());
  };
}

export function current<T>(s: Readable<T>): T {
  return get(s);
}
