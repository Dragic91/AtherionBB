// Typed wrappers for every Tauri command of the shell (src-tauri/src/commands.rs + engine.rs).
// Framework-free. Outside Tauri (plain `vite dev`) calls reject with code "no_tauri", except the
// few that have harmless browser fallbacks (bootstrap/settings), so a UI can render standalone.
import { invoke } from "@tauri-apps/api/core";
import type {
  LauncherUpdateInfo,
  AccountStats,
  ApiRealmStatus,
  ArmoryCharacter,
  ArmoryCharacterHit,
  ArmoryGuildHit,
  Bootstrap,
  Character,
  ContentFeed,
  ContentKind,
  DbKind,
  DbSearchResult,
  DeletedCharacterInfo,
  FeedChannelInfo,
  FriendList,
  SavedAccountInfo,
  Session,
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
  LogLine,
  ReleaseInfo,
  WizardPlan,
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
  /** Launcher self-update (§2.11): check the feed's launcher/<channel>/update.json (signature checked on download). */
  launcherUpdateCheck: () => call<LauncherUpdateInfo>("launcher_update_check"),
  launcherUpdateStatus: () => call<LauncherUpdateInfo>("launcher_update_status"),
  /** Downloads + verifies if needed, then the app quits and the installer relaunches it (refused while busy). */
  launcherUpdateInstall: () => call<void>("launcher_update_install"),
  settingsGet: () => call<Settings>("settings_get"),
  /** Partial patch; returns the sanitised, stored settings. */
  settingsSave: (patch: Partial<Settings>, reason?: string) => call<Settings>("settings_save", { settings: patch, reason }),
  /** Fixed link table key, or "discord-invite" (the configured invite, D-028a). */
  openExternal: (key: string) => call<void>("open_external", { key }),
  openFolder: (kind: FolderKind, profile?: ProfileId) => call<void>("open_folder", { kind, profile }),
  systemInfo: () => call<SystemInfo>("system_info"),
  /** Start with Windows (HKCU Run), optional --minimized. Also stored in settings. */
  autostartSet: (enabled: boolean, minimized: boolean) => call<void>("autostart_set", { enabled, minimized }),
  autostartGet: () => call<string | null>("autostart_get"),
  /** Labels of the native tray menu (top to bottom), for a preview in Settings. */
  trayMenu: () => call<string[]>("tray_menu"),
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
  /**
   * Plan for a profile that does not exist yet (Review step): files from the source (always copied,
   * D-030), files / bytes to download, free space. Read-only; hashes the source.
   */
  plan: (path: string, mode: "adopt" | "in-place" | "full", source?: string, profile?: ProfileId) =>
    call<WizardPlan>("wizard_plan", { path, mode, source, profile }),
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
  /** Version history: channel release + its previousVersion chain, newest first (signature-checked). */
  releases: (limit?: number) => call<(ReleaseInfo & { installed: boolean })[]>("releases_list", { limit }),
  /** Pin any listed version and install it now (roll back / forward). */
  rollbackTo: (version: string, profile?: ProfileId) => call<{ pinnedVersion: string }>("rollback_to", { version, profile }),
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
  /** Newest launcher log lines (JSON, redacted at write time), oldest first. */
  logTail: (lines?: number) => call<LogLine[]>("logs_tail", { lines }),
};

// ---------------------------------------------------------------- realm (TCP probe; the API status is account.realmStatus)
/** Client art (D-032): status of the local cache and a re-extract (runs in the background, event `client-art`). */
export const clientArt = {
  status: () => call<import("./types").ClientArtStatus>("client_art_status"),
  extract: () => call<import("./types").ClientArtStatus>("client_art_extract"),
};

export const realm = {
  /** TCP probe of auth 3724 / world 8085 (source "tcp-probe"): the fallback for account.realmStatus() (/v1/realm/status). */
  status: () => call<RealmStatus>("realm_status"),
};

// ---------------------------------------------------------------- account API (P16.5, src-tauri/src/account.rs)
// Errors: {code, message, status?, retryAfter?, field?}. `login_required` = the session was rejected (401) and has
// been cleared; `invalid_credentials` = wrong name/password; `rate_limited` + retryAfter (s); `api_unreachable` =
// offline (update/play keep working on the stored feed token).
export const account = {
  /** POST /v1/auth/login. The password is wiped in Rust after the request body is built; `remember` = DPAPI. */
  login: (account: string, password: string, remember: boolean) => call<Session>("auth_login", { account, password, remember }),
  /** Stored session checked with the API (+ refresh / feed-token rotation when < 3 days are left); null = none. */
  session: () => call<Session | null>("auth_session"),
  logout: () => call<void>("auth_logout"),
  refresh: () => call<Session>("auth_refresh"),
  saved: () => call<SavedAccountInfo[]>("accounts_saved"),
  switchTo: (name: string) => call<Session>("account_switch", { name }),
  forget: (name: string) => call<SavedAccountInfo[]>("account_forget", { name }),
  characters: () => call<Character[]>("account_characters"),
  charactersDeleted: () => call<DeletedCharacterInfo[]>("account_characters_deleted"),
  /** Sets the `at_login` flag; the client offers the change at the next character select. */
  characterService: (guid: number, service: "rename" | "customize" | "faction" | "race") =>
    call<{ guid: number; service: string; pendingServices: string[] }>("character_service", { guid, service }),
  characterDelete: (guid: number, confirmName: string) =>
    call<{ guid: number; restorableUntil: string | null }>("character_delete", { guid, confirmName }),
  characterRestore: (guid: number) => call<{ guid: number; name: string }>("character_restore", { guid }),
  stats: () => call<AccountStats>("account_stats"),
  friends: () => call<FriendList[]>("account_friends"),
  feedChannels: () => call<{ channels: FeedChannelInfo[] }>("feed_channels"),
  armorySearchCharacters: (q: string) => call<ArmoryCharacterHit[]>("armory_search", { q, kind: "character" }),
  armorySearchGuilds: (q: string) => call<ArmoryGuildHit[]>("armory_search", { q, kind: "guild" }),
  armoryCharacter: (name: string) => call<ArmoryCharacter>("armory_character", { name }),
  dbSearch: (kind: DbKind, q: string, page = 1) => call<DbSearchResult>("db_search", { kind, q, page }),
  content: (kind: ContentKind) => call<ContentFeed>("content_get", { kind }),
  realmStatus: () => call<ApiRealmStatus>("realm_status_api"),
};
