// Types of everything the Rust shell sends to the UI (LAUNCHER.md §3.11). Field names are the
// exact camelCase JSON the commands return. No framework code here.

export type ProfileId = "pristine" | "hd";
export type Channel = "stable" | "test";

export interface CommandError {
  code: string;
  message: string;
  /** Account API errors (P16.5) also carry these. */
  status?: number;
  /** Seconds, for code "rate_limited" (from Retry-After). */
  retryAfter?: number;
  field?: string;
}

/** The game executable a release / profile starts (D-042). Ascension.exe is the default. */
export type GameExe = "Ascension.exe" | "Atherion.exe";

export interface ProfileCfg {
  path: string;
  components: string[];
  /** D-042 per-profile override; absent / null = the installed release's `gameExe`, else Ascension.exe. */
  gameExe?: GameExe | null;
}

export interface UpdateWindow {
  enabled: boolean;
  startHour: number;
  endHour: number;
}

export interface WindowGeom {
  x: number | null;
  y: number | null;
  w: number;
  h: number;
  maximized: boolean;
}

/** `settings.json` (§2.8 + QoL keys). Secrets are never part of it. */
export interface Settings {
  schemaVersion: number;
  language: "en" | "de" | "fr" | "es" | "ru";
  languageSelected: boolean;
  startPage: "home" | "news" | "addons";
  launchBehavior: "close" | "minimize" | "tray" | "keep-open";
  autoLaunchAfterUpdate: boolean;
  rememberLogin: boolean;
  lastAccountName: string;
  ascensionHdPatches: boolean;
  clearCacheOnLaunch: boolean;
  graphicsCompatibility: boolean;
  disableGraphicsEnhancements: boolean;
  fixConfigRealmlist: boolean;
  prefillAccountName: boolean;
  /** P21: log the game in by itself with a one-time ticket (needs a signed-in launcher). */
  autoLogin: boolean;
  /** P21: after an automatic login, enter the last character. */
  autoEnterWorld: boolean;
  extraLaunchArgs: ("-console" | "-windowed" | "-d3d9")[];
  reducedMotion: "system" | "on" | "off";
  sound: boolean;
  theme: "system" | "dark" | "light";
  uiScale: number;
  channel: Channel;
  pinnedVersion: string | null;
  activeProfile: ProfileId;
  profiles: Partial<Record<ProfileId, ProfileCfg>>;
  libraryRoot: string;
  feedUrl: string;
  feedCaPin: string | null;
  realmEndpointOverride: string | null;
  /** Account / realm / armory API base (P16.5): https, or http on loopback / LAN / tailnet; "" = none. */
  apiUrl: string;
  autoCheckUpdates: boolean;
  checkIntervalMinutes: number;
  maxParallelDownloads: number;
  bandwidthLimitKbps: number;
  allowHardLinks: boolean;
  autoUpdateLauncher: boolean;
  notifyOnRelease: boolean;
  logLevel: "info" | "debug" | "trace";
  dismissedNotices: string[];
  window: WindowGeom;
  launchBehaviorAsked: boolean;
  returnOnGameExit: boolean;
  bandwidthLimitWhilePlayingKbps: number;
  updateWindow: UpdateWindow;
  startWithWindows: boolean;
  startMinimized: boolean;
  launchWindowMode: "default" | "windowed" | "fullscreen" | "windowed-fullscreen";
  launchResolution: string;
  addonSets: Record<string, string[]>;
  /** Window close button: ask (UI asks once), close, minimize, tray. */
  closeBehavior: "ask" | "close" | "minimize" | "tray";
  /** 0.8-1.5, text size on top of uiScale. */
  fontScale: number;
  /** Scheduler may download in the background (else notify only). */
  backgroundDownloads: boolean;
  /** "Pre-download upcoming patches automatically" (LAUNCHER.md §3.13; default on). */
  autoPredownload: boolean;
  /** Linux (Wine / Proton) launch; ignored on Windows. auto = umu-run, then wine, then Steam Proton. */
  wineRunner: WineRunnerChoice;
  /** custom only: the command put in front of the game executable (split into words, no shell). */
  wineCommand: string;
  /** "" = the launcher-managed prefix (WineStatus.defaultPrefix). */
  winePrefix: string;
  /** DXVK_HUD=0 for the game. */
  wineDxvkHudOff: boolean;
}

export type WineRunnerChoice = "auto" | "umu" | "wine" | "proton" | "custom";
export interface WineRunner {
  kind: "umu" | "wine" | "proton" | "custom";
  program: string;
  preArgs: string[];
  steamRoot?: string;
}
/** wine_status: what is installed and what Play would use with the stored settings (Linux only). */
export interface WineStatus {
  supported: boolean;
  detected: WineRunner[];
  chosen: WineRunner | null;
  error: { code: string; message: string } | null;
  defaultPrefix: string;
  prefix?: string;
}

export interface Bootstrap {
  version: string;
  identifier: string;
  feedConfigured: boolean;
  settings: Settings;
  settingsIssues: string[];
  corruptBackup: string | null;
  configDir: string;
  logDir: string;
  /** D-028a: Discord invite from the installer's feed.json; hide the card when null. */
  links: { discordInvite: string | null };
  /** std::env::consts::OS: "windows", "linux", "macos". */
  platform?: string;
}

export interface Component {
  id: string;
  title: string;
  description?: string;
  category?: string;
  default: boolean;
  dependsOn: string[];
  profiles?: ProfileId[];
}

export interface ReleaseInfo {
  version: string;
  channel: Channel;
  sequence: number;
  createdAt: string;
  notes: string;
  files: number;
  bytes: number;
  previousVersion: string | null;
  rollbackOf: string | null;
  /** Set on a release that was scheduled (pre-download): when it went / goes live (RFC 3339 UTC). */
  goLive?: string | null;
  /** D-042: the game executable this release starts (manifest `gameExe`; absent = Ascension.exe). */
  gameExe?: GameExe;
  minimumLauncherVersion: string | null;
  clearCache: boolean;
  components: Component[];
  /** true = feed unreachable, last verified copy used */
  offline: boolean;
}

export interface FeedStatus {
  base: {
    feedUrl: string;
    channel: Channel;
    pinnedVersion: string | null;
    tokenStored: boolean;
    keys: number;
  };
  ok: boolean;
  release?: ReleaseInfo;
  error?: CommandError;
}

export type Phase = "checking" | "downloading" | "applying" | "done";

/** `engine-progress` event (§3.6 "Progress"). */
export interface Progress {
  phase: Phase;
  bytesDone: number;
  bytesTotal: number;
  filesDone: number;
  filesTotal: number;
  rateBps: number;
  etaSec: number | null;
  current: string[];
}

export type OpKind = "install" | "update" | "repair";

export interface OpInfo {
  kind: OpKind;
  profile: ProfileId;
  startedMs: number;
  phase: Phase;
}

export interface GameInfo {
  profile: ProfileId;
  pid: number;
  startedMs: number;
}

export interface GameExit {
  pid: number;
  exitCode: number | null;
  runSecs: number;
  newErrorFiles: string[];
  crashed: boolean;
}

export interface ProfileStatus {
  id: ProfileId;
  path: string;
  components: string[];
  installedVersion: string | null;
  channel: Channel | null;
  updatedAt: string | null;
  pendingClearCache: boolean;
  running: boolean;
  /** D-042: the executable Play starts (per-profile override, else the installed release's `gameExe`, else Ascension.exe). */
  gameExe?: GameExe;
  /** D-042: the per-profile override from settings (`profiles.<id>.gameExe`), null = follow the release. */
  gameExeOverride?: GameExe | null;
  /** D-042: the executable the installed release asks for (state.json `gameExe`, else Ascension.exe), override ignored. */
  releaseGameExe?: GameExe;
}

/** `engine_state` snapshot. */
export interface EngineSnapshot {
  op: OpInfo | null;
  progress: Progress | null;
  game: GameInfo | null;
  lastExit: GameExit | null;
  resumable: { kind: OpKind; profile: ProfileId } | null;
  bandwidthKbps: number;
  /** Pre-download of a scheduled release (§3.13): its own op slot, so Play stays available. */
  predownload?: PredownloadSnapshot;
  activeProfile: ProfileId;
  profiles: ProfileStatus[];
}

export interface PredownloadSnapshot {
  op: { kind: "predownload"; profile: ProfileId; startedMs: number; phase: Phase } | null;
  progress: Progress | null;
  /** Why the last pre-download stopped: `paused` (player), `update` (an update needed the downloads), or an error code. */
  stopped: { profile: ProfileId; reason: string; message: string } | null;
}

/** `engine_check`'s `scheduled`: the channel's upcoming release (not live yet) for the checked profile. */
export interface ScheduledInfo {
  version: string;
  /** RFC 3339 UTC. */
  goLive: string;
  notes: string;
  sequence: number;
  /** Bytes this release takes from the feed (downloaded ones included). */
  bytesTotal: number;
  /** Of those, already in the profile's downloads (complete objects + partial ones). */
  bytesPresent: number;
  /** Every object downloaded and verified: it applies at go-live without downloading. */
  complete: boolean;
  running: boolean;
  stopped: { reason: string; message: string } | null;
  minimumLauncherVersion: string | null;
}

/** `predownload-state` event. */
export type PredownloadEvent =
  | { event: "started"; profile: ProfileId }
  | { event: "finished"; profile: ProfileId; result: { version: string; goLive: string; bytes: number; objects: number } }
  | { event: "paused" | "failed"; profile: ProfileId; reason: string; error: CommandError };

export interface OpResult {
  version: string;
  mode: "update" | "repair";
  added: number;
  replaced: number;
  deleted: number;
  kept: number;
  downloadBytes: number;
  seedFiles: number;
  seedBytes: number;
  hardLinks: boolean;
  download: { objects: number; bytesReceived: number; resumed: number; retries: number; elapsedMs: number } | null;
  elapsedMs: number;
  warnings: string[];
  notes: string;
}

/** `engine-state` event. */
export type EngineEvent =
  | { event: "started"; kind: OpKind; profile: ProfileId }
  | { event: "finished"; kind: OpKind; profile: ProfileId; result: OpResult }
  | { event: "failed"; kind: OpKind; profile: ProfileId; error: CommandError };

/** `game-state` event. */
export type GameEvent =
  | { state: "running"; pid: number; profile: ProfileId }
  | { state: "exited"; exit: GameExit };

/** `notice` event. */
export type Notice =
  | { kind: "update-available"; release: ReleaseInfo }
  | { kind: "update-scheduled"; window: UpdateWindow }
  | { kind: "crash"; exit: GameExit }
  | { kind: "play-failed"; error: CommandError }
  | { kind: "check"; result: CheckResult | null };

export interface CheckResult {
  release: ReleaseInfo;
  /** Upcoming scheduled release (pre-download), null when none. */
  scheduled?: ScheduledInfo | null;
  needsUpdate: boolean;
  add: string[];
  replace: string[];
  delete: { path: string; op: string }[];
  keep: { path: string; reason: string }[];
  downloadBytes: number;
  seedBytes: number;
  spaceNeeded: number;
  spaceFree: number;
  warnings: string[];
}

export type FolderPurpose = "new" | "in-place" | "source";

export interface FolderReport {
  path: string;
  purpose: "new-profile" | "manage-in-place" | "adopt-source";
  ok: boolean;
  problems: { code: string; message: string }[];
  contents: "missing" | "empty" | "client" | "profile" | "other";
  hasCoaMetadata: boolean;
  baseline: boolean;
  writable: boolean;
  hardLinks: boolean;
  freeBytes: number | null;
}

export interface DetectedClients {
  clients: string[];
  libraryRoot: string;
  suggested: Record<ProfileId, string>;
}

export interface ForeignMpq {
  path: string;
  size: number;
  dbcEntries: string[] | null;
  error: string | null;
  overridesDbc: boolean;
}

export interface ForeignReport {
  archives: ForeignMpq[];
  unknownFiles: string[];
  checkedWith: string | null;
}

export interface VerifyReport {
  version: string;
  ok: boolean;
  files: number;
  missing: string[];
  modified: string[];
  kept: [string, string][];
  foreign: ForeignReport;
  checkedAt: string;
  elapsedMs: number;
}

export interface PlayResult {
  updated: boolean;
  launched: boolean;
  pid?: number;
  steps?: { step: string; detail: string }[];
}

export interface UserAddon {
  folder: string;
  title: string;
  version: string;
  notes: string;
}

export interface WtfBackup {
  path: string;
  files: number;
  bytes: number;
}

export interface SystemInfo {
  os: string;
  osBuild: string;
  cpu: string;
  logicalCpus: number;
  ramBytes: number;
  gpus: string[];
}

export type RealmProbe = "online" | "login-only" | "offline";

export interface RealmStatus {
  host: string;
  status: RealmProbe;
  /** "tcp-probe" until the P16.5 API exists, then "api" */
  source: "tcp-probe" | "api";
  name?: string;
  playersOnline?: number;
  uptimeSec?: number;
}

export type FolderKind = "profile" | "addons" | "screenshots" | "wtf" | "logs" | "wtf-backups";

// ---- P16.5 account API (server/api routes/*.rs → src-tauri/src/account.rs → api.ts `account`)
/** `auth_login` / `auth_session` / `auth_refresh` / `account_switch`. Tokens never reach the UI. */
export interface Session {
  account: { id: number; name: string };
  expiresAt: string;
  feedToken: { channels: Channel[]; expiresAt: string };
  deviceName: string;
  /** true = the account server is unreachable; the stored session + feed token are used offline. */
  offline: boolean;
  /** Kept on this PC (DPAPI) — false = this run only. */
  remembered: boolean;
  /** Set when DPAPI failed and the session lives in memory only (LAUNCHER §2.3). */
  warning: string | null;
}
export interface SavedAccountInfo {
  name: string;
  /** epoch ms */
  lastUsed: number;
  active: boolean;
}
/** `GET /v1/account/characters` entry. */
export interface Character {
  guid: number;
  name: string;
  level: number;
  race: string;
  raceId: number;
  class: string;
  classId: number;
  gender: "Male" | "Female";
  faction: "Alliance" | "Horde";
  zoneId: number;
  zone: string | null;
  guild: string | null;
  guildRank: string | null;
  online: boolean;
  playedSec: number;
  /** copper */
  money: number;
  honorKills: number;
  lastLogout: string | null;
  pendingServices: ("rename" | "customize" | "faction" | "race")[];
  hidden: boolean;
}
export interface DeletedCharacterInfo {
  guid: number;
  name: string;
  level: number;
  race: string;
  class: string;
  deletedAt: string;
  restorableUntil: string | null;
}
export interface AccountStats {
  characters: number;
  maxLevel: number;
  maxLevelCount: number;
  playedSec: number;
  money: number;
  honorKills: number;
  achievements: number;
  byClass: { name: string; count: number }[];
  byRace: { name: string; count: number }[];
  byLevelBand: { band: string; count: number }[];
  table: Character[];
}
/** `GET /v1/account/friends`: in-game friend lists per own character. */
export interface FriendList {
  character: string;
  friends: { name: string; level: number; class: string; race: string; online: boolean; note: string | null }[];
}
export interface ArmoryCharacterHit {
  name: string;
  level: number;
  race: string;
  class: string;
  guild?: string;
}
export interface ArmoryGuildHit {
  name: string;
  memberCount: number;
}
export interface ArmoryCharacter {
  name: string;
  level: number;
  race: string;
  class: string;
  gender: string;
  lastSeen: "today" | "week" | "earlier";
  guild?: string;
  equipment: {
    slot: string;
    itemId: number;
    name: string;
    quality: number;
    itemLevel: number;
    /** ItemDisplayInfo id for a 3D viewer: item_template.displayid, or the active CoA transmog's (newer bb-api). */
    displayId?: number;
    /** Permanent enchant (SpellItemEnchantment id), 0 = none (newer bb-api). */
    enchantId?: number;
  }[];
  /** Character customisation (characters table), for a 3D viewer (newer bb-api). */
  appearance?: ArmoryAppearance;
  professions: { name: string; skill: number; max: number }[];
  achievementPoints: number;
  achievements: number;
  honorKills: number;
  badges: string[];
}
export interface ArmoryAppearance {
  skin: number;
  face: number;
  hairStyle: number;
  hairColor: number;
  facialStyle: number;
}
export type DbKind = "item" | "quest" | "npc" | "spell" | "zone";
export interface DbHit {
  id: number;
  name: string;
  /** items: item_template.displayid (client icon in the launcher). */
  displayId?: number;
  quality?: number;
  itemLevel?: number;
  requiredLevel?: number;
  level?: number;
  minLevel?: number;
  maxLevel?: number;
  subname?: string | null;
  rank?: number | string | null;
  parent?: string | null;
}
/** `GET /v1/db/items/{id}` (bb-api worlddb.rs item()). */
export interface DbItemDetail {
  id: number;
  name: string;
  description: string | null;
  quality: number;
  itemLevel: number;
  requiredLevel: number;
  class: number;
  subclass: number;
  inventoryType: number;
  bonding: number;
  armor: number;
  damage: { min: number; max: number; type: number; delayMs: number };
  stats: { type: number; value: number }[];
  spells: { id: number; name: string; trigger: number }[];
  itemSet?: number | null;
  maxDurability?: number;
  sellPrice?: number;
  allowableClass?: number;
  stackable?: number;
  /** item_template.displayid (bb-api >= 2026-11-17): the dressing room's 3D preview. */
  displayId?: number;
}

export interface DbSearchResult {
  type: DbKind;
  q: string;
  page: number;
  pageSize: number;
  hasMore: boolean;
  results: DbHit[];
}
export type ContentKind = "news" | "patch-notes" | "timeline" | "dev-feed";
/** Website content build item (`website/dist-feed/news.json`). */
export interface NewsItem {
  id: string;
  date: string;
  category: "release" | "maintenance" | "news" | string;
  title: string;
  body: string;
  url?: string;
  summary?: string;
  version?: string;
}
export interface ContentFeed {
  schema?: number;
  items: NewsItem[];
}
/** `GET /v1/realm/status` */
export interface ApiRealmStatus {
  name: string;
  online: boolean;
  authOnline: boolean;
  flags: number;
  population: number;
  uptimeSec: number;
  playersOnline: number;
  build: number;
  dbcSet: string;
  checkedAt: string;
}
export interface FeedChannelInfo {
  id: Channel | string;
  /** "Live" (stable) / "PTR" (test) */
  name: string;
  allowed: boolean;
}

export interface WizardPlan {
  version: string;
  files: number;
  filesFromSource: number;
  seedBytes: number;
  filesToDownload: number;
  downloadBytes: number;
  spaceNeeded: number;
  freeBytes: number;
  /** D-030: seed files are copied, never hard-linked to the source. */
  copiesFromSource: boolean;
  warnings: string[];
}

/** One `launcher-YYYYMMDD.jsonl` entry. */
export interface LogLine {
  ts: string;
  level: string;
  target: string;
  msg: string;
  fields?: Record<string, unknown>;
}

/** Client-art cache (D-032, src-tauri/src/art.rs): real WoW/Ascension art extracted at runtime from the
 *  player's own Standard profile into %LOCALAPPDATA%\Bronzebeard\Launcher\client-art, never bundled. */
/** `model_status` (src-tauri/src/model.rs): the armory 3D model service. */
export interface ModelServiceStatus {
  /** noclient = no installed profile to read models from; idle = not opened yet; loading = opening the client (~30 s). */
  state: "noclient" | "idle" | "loading" | "ready" | "error";
  error: string | null;
  source: string | null;
  elapsedMs: number;
  /** `http://bbmodel.localhost/` */
  baseUrl: string;
}
/** `talent_data` (src-tauri/src/model.rs). */
export interface TalentDataReply {
  state: ModelServiceStatus["state"];
  error: string | null;
  tree: import("./facade/types").TalentTree | null;
  baseUrl: string;
}
export interface ClientArtStatus {
  ready: boolean;
  running: boolean;
  files: number;
  missing: string[];
  done: number;
  total: number;
  error: string | null;
  /** client folder the art is read from (null = no profile yet) */
  source: string | null;
  /** where the WebView loads the images (`http://bbart.localhost/`) */
  baseUrl: string;
}

/** `launcher_update_check` / `launcher_update_status` / event `launcher-update` (LAUNCHER.md §2.11). */
export interface LauncherUpdateInfo {
  available: boolean;
  version: string | null;
  current: string;
  notes?: string | null;
  rollback?: boolean;
  downloaded: boolean;
  reason?: string;
}
