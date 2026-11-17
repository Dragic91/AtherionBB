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
  WineStatus,
  UserAddon,
  VerifyReport,
  WtfBackup, DbItemDetail } from "./types";
import type * as S from "./facade/shop-types";
import type { AddonCatalog, AddonDeleteResult, AddonEnableResult, NewsSeen, PlaySessions, WhatsNew } from "./facade/types";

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
  /** Linux: detected Wine runners and the one Play would use (supported:false on Windows). */
  wineStatus: () => call<WineStatus>("wine_status"),
  /** Start with Windows (HKCU Run), optional --minimized. Also stored in settings. */
  autostartSet: (enabled: boolean, minimized: boolean) => call<void>("autostart_set", { enabled, minimized }),
  autostartGet: () => call<string | null>("autostart_get"),
  /** Quit for real (saves the window geometry, stops a running download), whatever closeBehavior says. */
  quit: () => call<void>("app_quit"),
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
  /** Repair dialog options: restoreToggles (default true) re-enables `.DISABLED` patches / DLLs, restoreUserEditable
   * (default false) also resets user-editable files (dxvk.conf, …). */
  repair: (profile?: ProfileId, opts: { restoreToggles?: boolean; restoreUserEditable?: boolean } = {}) =>
    call<void>("engine_repair", { profile, restoreToggles: opts.restoreToggles, restoreUserEditable: opts.restoreUserEditable }),
  /** Read-only full hash check + foreign MPQ scan. */
  verify: (profile?: ProfileId) => call<VerifyReport>("engine_verify", { profile }),
  /** Stops downloads, keeps .part files. */
  pause: () => call<void>("engine_pause"),
  /** Re-runs the paused / failed op; finished objects are not downloaded again. */
  resume: () => call<void>("engine_resume"),
  /** Pre-download the channel's scheduled release in the background (never applied before its go-live). */
  predownloadStart: (profile?: ProfileId) => call<void>("predownload_start", { profile }),
  /** Pause the pre-download; the partial files stay and `predownloadStart` resumes. */
  predownloadPause: () => call<void>("predownload_pause"),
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
  /** Every Interface\AddOns folder with its .toc, plus the characters' AddOns.txt entries. */
  catalog: (profile?: ProfileId) => call<AddonCatalog>("addons_catalog", { profile }),
  /** Write AddOns.txt for one character ("ACCOUNT/Realm/Name") or, with null, every character. Backs up WTF first; refused while the game runs. */
  enable: (character: string | null, changes: { folder: string; enabled: boolean }[], profile?: ProfileId) =>
    call<AddonEnableResult>("addons_enable", { profile, character, changes }),
  /** Delete a user add-on folder (Recycle Bin, else moved into .bronzebeard). Refused for release-installed folders. */
  remove: (folder: string, profile?: ProfileId) => call<AddonDeleteResult>("addons_delete", { profile, folder }),
};

// ---------------------------------------------------------------- play + client maintenance
export const client = {
  /** Full Play sequence (update first if needed, toggles, cache, realmlist, Config.wtf, spawn). */
  /** `behavior` = a one-off launchBehavior for this launch (the first-Play prompt without "remember"). */
  play: (profile?: ProfileId, behavior?: "close" | "minimize" | "tray" | "keep-open") => call<PlayResult>("play", { profile, behavior }),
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
  /** Writes Atherion-diagnostics-<ts>.zip to the Desktop; returns its path. Nothing is uploaded. */
  export: () => call<string>("diagnostics_export"),
  /** 10-line text for the clipboard. */
  summary: () => call<string>("diagnostics_summary"),
  /** Newest launcher log lines (JSON, redacted at write time), oldest first. */
  logTail: (lines?: number) => call<LogLine[]>("logs_tail", { lines }),
};

// ---------------------------------------------------------------- realm (TCP probe; the API status is account.realmStatus)
/** Client art (D-032): status of the local cache and a re-extract (runs in the background, event `client-art`). */
export const model = {
  /** `start: true` opens the client in the background when it is not open yet. */
  status: (start = false) => call<import("./types").ModelServiceStatus>("model_status", { start }),
  /** Talent Builder trees of one class; opens the client in the background like `status(true)`. */
  talents: (classId: number) => call<import("./types").TalentDataReply>("talent_data", { classId }),
};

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
  /** POST /v1/auth/login. The password is wiped in Rust after the request body is built; `remember` = DPAPI.
   *  2FA accounts: 401 `otp_required` without a code (no `field`) or with a wrong one (`field` "otp" / "recoveryCode"). */
  login: (account: string, password: string, remember: boolean, otp?: string, recoveryCode?: string) =>
    call<Session>("auth_login", { account, password, remember, otp: otp ?? null, recoveryCode: recoveryCode ?? null }),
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
  /** Moves the offline character to its hearthstone bind point (per-character cooldown). */
  characterUnstuck: (guid: number) =>
    call<{ guid: number; mapId: number; zoneId: number; zone: string | null; nextAvailableAt: string }>("character_unstuck", { guid }),
  /** POST /v1/bugs. `attachDiagnostics` = the shell adds the redacted 10-line diagnostics summary (never logs/files). */
  bugSubmit: (
    report: { category: string; title: string; body: string; characterGuid?: number; zone?: string; clientVersion?: string },
    attachDiagnostics: boolean,
  ) => call<{ id: number; status: string; createdAt: string }>("bug_report_submit", { report, attachDiagnostics }),
  /** GET /v1/bugs/mine: the account's reports (newest 50) with status. */
  bugsMine: () => call<{ reports: Record<string, unknown>[] }>("bug_reports_mine"),
  stats: () => call<AccountStats>("account_stats"),
  friends: () => call<FriendList[]>("account_friends"),
  feedChannels: () => call<{ channels: FeedChannelInfo[] }>("feed_channels"),
  armorySearchCharacters: (q: string) => call<ArmoryCharacterHit[]>("armory_search", { q, kind: "character" }),
  armorySearchGuilds: (q: string) => call<ArmoryGuildHit[]>("armory_search", { q, kind: "guild" }),
  armoryCharacter: (name: string) => call<ArmoryCharacter>("armory_character", { name }),
  dbSearch: (kind: DbKind, q: string, page = 1) => call<DbSearchResult>("db_search", { kind, q, page }),
  dbItem: (id: number) => call<DbItemDetail>("db_detail", { kind: "item", id }),
  content: (kind: ContentKind) => call<ContentFeed>("content_get", { kind }),
  realmStatus: () => call<ApiRealmStatus>("realm_status_api"),
};

// ---------------------------------------------------------------- launcher QoL (src-tauri/src/qol.rs, local files only)
export const qol = {
  /** What's new for the running launcher version (once, after a self-update); null = nothing to show. */
  whatsNewGet: () => call<WhatsNew | null>("whats_new_get"),
  whatsNewDismiss: () => call<void>("whats_new_dismiss"),
  /** seen news / patch-note ids of the active account */
  newsSeenGet: () => call<NewsSeen>("news_seen_get"),
  newsSeenMark: (ids: string[]) => call<void>("news_seen_mark", { ids }),
  /** play time recorded on this PC */
  playSessions: () => call<PlaySessions>("play_sessions_get"),
  /** the `atherion://` link that started / reached the launcher and was not handled yet (src-tauri/src/deeplink.rs) */
  deepLinkTake: () => call<import("./facade/deeplink").DeepLink | null>("deep_link_take"),
};

// ---------------------------------------------------------------- shop (P20.16, src-tauri/src/shop.rs → bb-api /v1/shop/*)
// Shapes: facade/shop-types.ts (= the API JSON, spec §11 launcher note). Public reads send the session when signed in
// (owned / wishlist flags); the catalog answers from the shell's cache with `offline: true` when the API is unreachable.
export const shop = {
  config: () => call<S.ShopConfig>("shop_config"),
  catalog: (query: S.ShopQuery) => call<S.ShopCatalog>("shop_catalog", { query }),
  offer: (sku: string) => call<S.ShopOfferDetail>("shop_offer", { sku }),
  suggest: (q: string) => call<{ suggestions: S.ShopSuggestion[] }>("shop_suggest", { q }),
  packs: () => call<S.ShopPacks>("shop_packs"),
  wallet: () => call<S.ShopWallet>("shop_wallet"),
  ledger: (page = 1) => call<S.ShopList<S.ShopLedgerRow>>("shop_ledger", { page }),
  orderCreate: (order: S.NewShopOrder) => call<S.ShopOrder>("shop_order_create", { order }),
  orders: (page = 1) => call<S.ShopList<S.ShopOrder>>("shop_orders", { page }),
  order: (id: string) => call<S.ShopOrder>("shop_order", { id }),
  orderCancel: (id: string) => call<S.ShopOrder>("shop_order_cancel", { id }),
  refundRequest: (id: string, reason: string, lines?: number[]) => call<S.ShopOrder>("shop_refund_request", { id, lines, reason }),
  orderResend: (id: string) => call<S.ShopOrder>("shop_order_resend", { id }),
  /** "Preview in game" (bb-api POST /offers/{sku}/preview) */
  preview: (sku: string) => call<{ sku: string; queued: boolean }>("shop_preview", { sku }),
  wishlist: () => call<{ items: S.ShopWishItem[] }>("shop_wishlist"),
  wishlistPut: (sku: string, notifySale = true) => call<S.ShopWishItem>("shop_wishlist_put", { sku, notifySale }),
  wishlistDelete: (sku: string) => call<void>("shop_wishlist_delete", { sku }),
  notices: () => call<S.ShopNotices>("shop_notices"),
  noticesSeen: (ids?: string[]) => call<{ unseen: number }>("shop_notices_seen", { ids }),
  /** wake the shell's background notices poll (badge + toasts) now */
  noticesPoll: () => call<void>("shop_notices_poll"),
  /** creates the payment and opens the checkout page in the system browser (never a webview) */
  checkout: (packSku: string, idemKey: string) => call<S.ShopCheckout>("shop_checkout", { packSku, idemKey }),
  payments: (page = 1) => call<S.ShopList<S.ShopPayment>>("shop_payments", { page }),
  payment: (id: string) => call<S.ShopPayment>("shop_payment", { id }),
  /** extract these item icons / collection art from the player's client (D-032); event `client-art` when done */
  artEnsure: (icons: string[], art: string[] = []) => call<{ queued: number; running: boolean; error?: string }>("shop_art_ensure", { icons, art }),
};
