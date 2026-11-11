// Typed bridge to the Rust shell (LAUNCHER.md §3.11). Outside Tauri (plain `vite dev` in a
// browser) every call falls back to local defaults so the UI can be developed standalone.
import { invoke } from "@tauri-apps/api/core";

export type Settings = Record<string, unknown> & {
  schemaVersion: number;
  launchBehavior: "close" | "minimize" | "tray" | "keep-open";
  channel: "stable" | "test";
  reducedMotion: "system" | "on" | "off";
  theme: "system" | "dark" | "light";
  uiScale: number;
  activeProfile: "pristine" | "hd";
  maxParallelDownloads: number;
  checkIntervalMinutes: number;
  logLevel: "info" | "debug" | "trace";
  ascensionHdPatches: boolean;
  fixConfigRealmlist: boolean;
  clearCacheOnLaunch: boolean;
  autoCheckUpdates: boolean;
  startPage: "home" | "news" | "addons";
};

export interface Bootstrap {
  version: string;
  identifier: string;
  settings: Settings;
  settingsIssues: string[];
  corruptBackup: string | null;
  configDir: string;
  logDir: string;
  feedConfigured: boolean;
}

export interface CommandError {
  code: string;
  message: string;
}

export const inTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

const browserDefaults: Settings = {
  schemaVersion: 1,
  launchBehavior: "minimize",
  channel: "stable",
  reducedMotion: "system",
  theme: "dark",
  uiScale: 1,
  activeProfile: "pristine",
  maxParallelDownloads: 4,
  checkIntervalMinutes: 60,
  logLevel: "info",
  ascensionHdPatches: true,
  fixConfigRealmlist: true,
  clearCacheOnLaunch: false,
  autoCheckUpdates: true,
  startPage: "home",
};

export async function bootstrap(): Promise<Bootstrap> {
  if (!inTauri) {
    return {
      version: "0.1.0-browser",
      identifier: "bronzebeard.reborn.launcher",
      settings: { ...browserDefaults },
      settingsIssues: [],
      corruptBackup: null,
      configDir: "(browser)",
      logDir: "(browser)",
      feedConfigured: false,
    };
  }
  return invoke<Bootstrap>("bootstrap");
}

export async function settingsSave(s: Settings): Promise<Settings> {
  if (!inTauri) return { ...browserDefaults, ...s };
  return invoke<Settings>("settings_save", { settings: s });
}

export async function openExternal(key: string): Promise<void> {
  if (!inTauri) return;
  await invoke("open_external", { key });
}

export async function windowAction(action: "minimize" | "toggleMaximize" | "close"): Promise<void> {
  if (!inTauri) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const w = getCurrentWindow();
  if (action === "minimize") await w.minimize();
  else if (action === "toggleMaximize") await w.toggleMaximize();
  else await w.close();
}
