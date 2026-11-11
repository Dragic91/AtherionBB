// Typed wrappers for every Tauri command of the shell (src-tauri/src/commands.rs + engine.rs).
// Framework-free. Outside Tauri (plain `vite dev`) calls reject with code "no_tauri", except the
// few that have harmless browser fallbacks (bootstrap/settings), so a UI can render standalone.
import { invoke } from "@tauri-apps/api/core";
import type {
  Bootstrap,
  CheckResult,
  CommandError,
  DetectedClients,
  EngineSnapshot,
  FeedStatus,
  FolderKind,
  FolderPurpose,
  FolderReport,
  ForeignReport,
  PlayResult,
  ProfileId,
  RealmStatus,
  Settings,
  SystemInfo,
  UserAddon,
  VerifyReport,
  WtfBackup,
} from "./types";

export const inTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/** Every rejection is a `CommandError` ({code, message}). */
export function asError(e: unknown): CommandError {
  if (e && typeof e === "object" && "code" in e && "message" in e) return e as CommandError;
  return { code: "unknown", message: String(e) };
}

async function call<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  if (!inTauri) throw { code: "no_tauri", message: `${cmd}: not running inside the launcher` } as CommandError;
  try {
    return await invoke<T>(cmd, args);
  } catch (e) {
    throw asError(e);
  }
}

// ---------------------------------------------------------------- app + settings
export const app = {
  bootstrap: () => call<Bootstrap>("bootstrap"),
  settingsGet: () => call<Settings>("settings_get"),
  /** Partial patch; returns the sanitised, stored settings. */
  settingsSave: (patch: Partial<Settings>) => call<Settings>("settings_save", { settings: patch }),
  /** Fixed link table key, or "discord-invite" (the configured invite, D-028a). */
  openExternal: (key: string) => call<void>("open_external", { key }),
  openFolder: (kind: FolderKind, profile?: ProfileId) => call<void>("open_folder", { kind, profile }),
  systemInfo: () => call<SystemInfo>("system_info"),
  /** Start with Windows (HKCU Run), optional --minimized. Also stored in settings. */
  autostartSet: (enabled: boolean, minimized: boolean) => call<void>("autostart_set", { enabled, minimized }),
  autostartGet: () => call<string | null>("autostart_get"),
};

// ---------------------------------------------------------------- feed
export const feed = {
  /** Device token (owner bootstrap before login exists); stored with DPAPI, never in settings. */
  tokenSet: (token: string) => call<void>("feed_token_set", { token }),
  tokenClear: () => call<void>("feed_token_clear"),
  /** Fetches + verifies the channel manifest now. */
  status: () => call<FeedStatus>("feed_status"),
};

// ---------------------------------------------------------------- wizard + profiles
export const wizard = {
  probeFolder: (path: string, purpose: FolderPurpose) => call<FolderReport>("wizard_probe_folder", { path, purpose }),
  detectClients: () => call<DetectedClients>("wizard_detect_clients"),
  /**
   * Create a profile and start the install op (events report progress).
   * mode "adopt": seed from `source` read-only (hard links / copies, 0 bytes for unchanged files);
   * "in-place": the folder becomes the profile; "full": download everything.
   */
  createProfile: (profile: ProfileId, path: string, mode: "adopt" | "in-place" | "full", source?: string) =>
    call<void>("profile_create", { profile, path, mode, source }),
  /** Forget a profile; `removeFiles` uninstalls owned files (+ `removeUserData`: WTF, Screenshots, AddOns). */
  removeProfile: (profile: ProfileId, removeFiles: boolean, removeUserData: boolean) =>
    call<unknown>("profile_remove", { profile, removeFiles, removeUserData }),
};

// ---------------------------------------------------------------- engine (updates, repair, verify)
export const engine = {
  state: () => call<EngineSnapshot>("engine_state"),
  /** Plan only. mode "repair" = what Repair would reset (confirm dialog). */
  check: (profile?: ProfileId, mode: "update" | "repair" = "update") =>
    call<CheckResult>("engine_check", { profile, mode }),
  update: (profile?: ProfileId) => call<void>("engine_update", { profile }),
  repair: (profile?: ProfileId) => call<void>("engine_repair", { profile }),
  /** Read-only full hash check + foreign MPQ scan. */
  verify: (profile?: ProfileId) => call<VerifyReport>("engine_verify", { profile }),
  /** Stops downloads, keeps .part files. */
  pause: () => call<void>("engine_pause"),
  /** Re-runs the paused / failed op; finished objects are not downloaded again. */
  resume: () => call<void>("engine_resume"),
  /** Live limit for the running download (KiB/s, 0 = unlimited); settings unchanged. */
  setBandwidth: (kbps: number) => call<void>("engine_set_bandwidth", { kbps }),
  /** Pin the previous release and install it (one-PC rollback). */
  rollbackPrevious: (profile?: ProfileId) => call<{ pinnedVersion: string }>("rollback_previous", { profile }),
  unpin: () => call<void>("unpin"),
};

// ---------------------------------------------------------------- addons (components)
export const addons = {
  /** Enable exactly these optional components for the profile, then update. */
  setComponents: (components: string[], profile?: ProfileId) => call<void>("components_set", { profile, components }),
  /** Apply a named set from settings.addonSets. */
  applySet: (name: string, profile?: ProfileId) => call<void>("addon_set_apply", { profile, name }),
  /** Folders in Interface\AddOns the release does not own ("Your addons", read-only). */
  userAddons: (profile?: ProfileId) => call<UserAddon[]>("addons_user", { profile }),
};

// ---------------------------------------------------------------- play + client maintenance
export const client = {
  /** Full Play sequence (update first if needed, toggles, cache, realmlist, Config.wtf, spawn). */
  play: (profile?: ProfileId) => call<PlayResult>("play", { profile }),
  clearCache: (profile?: ProfileId) => call<{ existed: boolean; files: number; bytes: number }>("cache_clear", { profile }),
  foreignScan: (profile?: ProfileId) => call<ForeignReport>("foreign_scan", { profile }),
  /** Rename a foreign Data\*.MPQ to .DISABLED. Returns the new path. */
  foreignDisable: (path: string, profile?: ProfileId) => call<string>("foreign_disable", { profile, path }),
  wtfBackup: (profile?: ProfileId) => call<WtfBackup>("wtf_backup", { profile }),
  wtfBackups: () => call<{ name: string; bytes: number }[]>("wtf_backups_list"),
  /** Restore by archive name; the current WTF is moved aside first (path returned). */
  wtfRestore: (name: string, profile?: ProfileId) => call<string>("wtf_restore", { profile, name }),
};

// ---------------------------------------------------------------- support
export const diagnostics = {
  preview: () => call<{ name: string; bytes: number }[]>("diagnostics_preview"),
  /** Writes Bronzebeard-diagnostics-<ts>.zip to the Desktop; returns its path. Nothing is uploaded. */
  export: () => call<string>("diagnostics_export"),
  /** 10-line text for the clipboard. */
  summary: () => call<string>("diagnostics_summary"),
};

// ---------------------------------------------------------------- realm (fallback probe until P16.5)
export const realm = {
  /** TCP probe of auth 3724 / world 8085 (source "tcp-probe"). P16.5 switches to /v1/realm/status. */
  status: () => call<RealmStatus>("realm_status"),
};
