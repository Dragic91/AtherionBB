// UI-facing types of the facade (`$engine/facade`): the surface every launcher UI codes against
// (first written for ui-v2 "Forgelight"). The facade maps the raw shell commands/events
// (`../types.ts`) onto these. Fields that only a P16.5 server API can fill are documented as such.

import type { PredownloadState } from "./predownload-logic";
import type { GameExe } from "../types";
export type { PredownloadPhase, PredownloadState } from "./predownload-logic";
export type ProfileId = "pristine" | "hd";
export type Channel = "stable" | "test";
/** UI languages (ui-v3 src/lib/i18n; the shell validates the same list, src-tauri settings.rs LANGUAGES). */
export type Language = "en" | "de" | "fr" | "es" | "ru";

/** Play-button state machine, LAUNCHER.md §2.6 (plus Launching between Ready and GameRunning). */
export type PlayState =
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

/** Engine phases (§3.7) as reported by `engine-progress`. */
export type Phase =
  | "checking"
  | "downloading"
  | "verifying"
  | "staging"
  | "applying"
  | "committing"
  | "repairing";

export interface Progress {
  phase: Phase;
  bytesDone: number;
  bytesTotal: number;
  filesDone: number;
  filesTotal: number;
  /** EWMA over 5 s, bytes/second. */
  rateBps: number;
  etaSec: number;
  current: string[];
}

// ---------------------------------------------------------------- bug reports (bb-api POST /v1/bugs, GET /v1/bugs/mine)
export type BugCategory = "gameplay" | "quest" | "item" | "npc" | "launcher" | "website" | "other";
export type BugStatus = "open" | "confirmed" | "fixed" | "wontfix";
/** The "Report a bug" form. `characterGuid` = one of the account's characters (null = none). */
export interface BugForm {
  category: BugCategory | "";
  title: string;
  body: string;
  characterGuid: number | null;
  zone?: string;
  /** Installed client release (engine state `installedVersion`); the shell adds the launcher version itself. */
  clientVersion?: string | null;
}
export interface BugReport {
  id: number;
  category: BugCategory;
  title: string;
  body: string;
  character: string | null;
  zone: string | null;
  status: BugStatus;
  /** Short public answer from the team. */
  staffNote: string | null;
  source: "launcher" | "web";
  diagnosticsAttached: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface CommandError {
  code: string;
  message: string;
  details?: string;
  /** Launch-sequence step or engine phase that failed. */
  step?: string;
  /** Account API: the input the error is about (`otp_required` with a field = the sent code was wrong). */
  field?: string;
  /** Account API: seconds to wait (`rate_limited`). */
  retryAfter?: number;
}

/** The second factor of a sign-in to an account with two-factor authentication (one of the two). */
export type SecondFactor = { otp: string; recoveryCode?: undefined } | { recoveryCode: string; otp?: undefined };

export type BlockedReason = "launcher-update" | "login" | "feed-unreachable";

export interface EngineState {
  profile: ProfileId;
  play: PlayState;
  installedVersion: string | null;
  targetVersion: string | null;
  /** Bytes to download for the pending update (UpdateAvailable). */
  updateBytes: number;
  updateFiles: number;
  progress: Progress | null;
  error: CommandError | null;
  blocked: BlockedReason | null;
  /** epoch ms when the game process started (GameRunning). */
  gameStartedAt: number | null;
  lastVerifiedAt: number | null;
  /** The channel selected in settings (Live = stable, PTR = test). */
  channel: Channel;
  /** The channel the installed client release came from (state.json); null = nothing installed. When it differs
   *  from `channel` the installed build is NOT the selected channel's (P16.6: the card read "Live" over a PTR build). */
  installedChannel: Channel | null;
  /** The channel's next release, scheduled for a later go-live (pre-download, LAUNCHER.md §3.13); null = none. */
  predownload: PredownloadState | null;
  /** D-042: per profile, the executable its installed release asks for (override not applied; absent = Ascension.exe).
   *  Settings shows "will start" = `effectiveGameExe(profiles.<id>.gameExe, releaseGameExe[id])`. */
  releaseGameExe?: Partial<Record<ProfileId, GameExe>>;
}

export type RealmOnline = "online" | "login-only" | "offline" | "unknown";

export interface RealmStatus {
  /** "tcp-probe" (ports 3724/8085 only: no players, uptime or population until the P16.5 API) or "api". */
  source?: "tcp-probe" | "api";
  name: string;
  online: RealmOnline;
  playersOnline: number;
  population: "Low" | "Medium" | "High" | "Full";
  uptimeSec: number;
  build: number;
  endpoint: { id: string; host: string };
  latencyMs: number | null;
  /** realm.json dbcSet equals the installed release's requires.dbcSet. */
  dbcMatch: boolean;
  checkedAt: number;
}

export type NewsCategory = "release" | "maintenance" | "news";

export interface NewsItem {
  id: string;
  date: string;
  category: NewsCategory;
  title: string;
  summary: string;
  /** CommonMark subset: #/## headings, **bold**, *em*, - lists, [links](https://…). */
  body: string;
  /** Local art key (never a remote URL — strict CSP). */
  image: string;
  url?: string;
}

export interface Release {
  version: string;
  channel: Channel;
  sequence: number;
  createdAt: string;
  sizeBytes: number;
  notes: string;
  rollbackOf: string | null;
  installed: boolean;
}

export interface Component {
  id: string;
  title: string;
  description: string;
  category: string;
  dependsOn: string[];
  profiles: ProfileId[];
  enabled: boolean;
  core: boolean;
  sizeBytes: number;
  version: string;
}

export interface UserAddon {
  folder: string;
  title: string;
  version: string;
  notes: string;
}

export interface Character {
  name: string;
  level: number;
  race: string;
  class: string;
  online: boolean;
}

export interface Session {
  /** true = a local "not signed in" session (Play offline); the launcher runs on the stored feed token. */
  local?: boolean;
  account: { id: number; name: string };
  expiresAt: string;
  feedToken: { channels: Channel[]; expiresAt: string };
  deviceName: string;
  offline: boolean;
}

export type LaunchBehavior = "close" | "minimize" | "tray" | "keep-open";

/** settings.json, LAUNCHER.md §2.8 (every key). */
export interface Settings {
  schemaVersion: number;
  language: Language;
  languageSelected: boolean;
  startPage: "home" | "news" | "addons";
  launchBehavior: LaunchBehavior;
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
  extraLaunchArgs: string[];
  reducedMotion: "system" | "on" | "off";
  sound: boolean;
  theme: "system" | "dark" | "light";
  uiScale: number;
  channel: Channel;
  pinnedVersion: string | null;
  activeProfile: ProfileId;
  /** `gameExe` (D-042): per-profile game executable override; absent / null = follow the installed release. */
  profiles: Partial<Record<ProfileId, { path: string; components: string[]; gameExe?: GameExe | null }>>;
  libraryRoot: string;
  feedUrl: string;
  feedCaPin: string | null;
  realmEndpointOverride: string | null;
  /** Account server (P16.5, server/api); optional so UI mocks need not set it. */
  apiUrl?: string;
  autoCheckUpdates: boolean;
  checkIntervalMinutes: number;
  maxParallelDownloads: number;
  bandwidthLimitKbps: number;
  allowHardLinks: boolean;
  autoUpdateLauncher: boolean;
  notifyOnRelease: boolean;
  logLevel: "info" | "debug" | "trace";
  dismissedNotices: string[];
  window: { x: number | null; y: number | null; w: number; h: number; maximized: boolean };
  /** Linux (Wine / Proton) launch, docs/systems/LINUX.md; ignored on Windows. */
  wineRunner: WineRunnerChoice;
  wineCommand: string;
  /** "" = the launcher-managed prefix. */
  winePrefix: string;
  wineDxvkHudOff: boolean;
}

export type WineRunnerChoice = "auto" | "umu" | "wine" | "proton" | "custom";
export interface WineRunner {
  kind: "umu" | "wine" | "proton" | "custom";
  program: string;
  preArgs: string[];
  steamRoot?: string;
}
/** wine_status (Linux): what is installed and what Play would use with the stored settings. */
export interface WineStatus {
  supported: boolean;
  detected: WineRunner[];
  chosen: WineRunner | null;
  error: { code: string; message: string } | null;
  defaultPrefix: string;
  prefix?: string;
}

/** Exactly the shell sanitiser's allow-list (settings.rs LAUNCH_ARGS). */
export const EXTRA_ARGS_ALLOWED = ["-console", "-windowed", "-d3d9"] as const;

export interface Bootstrap {
  version: string;
  identifier: string;
  settings: Settings;
  settingsIssues: string[];
  corruptBackup: string | null;
  configDir: string;
  logDir: string;
  feedConfigured: boolean;
  firstRun: boolean;
  /** "windows" / "linux" / "macos" (the Wine settings show on Linux only). */
  platform: string;
}

export type SourceMode = "adopt" | "in-place" | "full";

export interface FolderCheck {
  id: string;
  label: string;
  ok: boolean;
  detail?: string;
}

export interface FolderProbe {
  path: string;
  ok: boolean;
  kind: "empty" | "client" | "profile" | "other";
  hardLinks: boolean;
  freeBytes: number;
  checks: FolderCheck[];
}

export interface InstallPlan {
  /** Release the plan is for. */
  version?: string;
  /** Files are copied from the source folder (D-030: never hard-linked to it). */
  copiesFromSource?: boolean;
  spaceNeeded?: number;
  filesFromSource: number;
  filesToDownload: number;
  downloadBytes: number;
  freeBytes: number;
  etaSec: number;
}

export type CheckStatus = "ok" | "warn" | "fail" | "running";

export interface DiagCheck {
  id: string;
  label: string;
  status: CheckStatus;
  detail: string;
}

export interface Diagnostics {
  system: { label: string; value: string }[];
  checks: DiagCheck[];
  logTail: { ts: string; level: "INFO" | "WARN" | "ERROR" | "DEBUG"; target: string; msg: string }[];
  exportContents: string[];
}

export interface VerifyReport {
  ok: number;
  modified: string[];
  missing: string[];
  toggles: string[];
  foreignMpqs: { path: string; overridesDbc: boolean }[];
}

export interface Notice {
  id: string;
  level: "info" | "success" | "warn" | "error";
  title: string;
  body: string;
  at: number;
  read: boolean;
}

export interface LauncherUpdate {
  available: boolean;
  version: string | null;
  downloaded: boolean;
}

export type ExternalKey = "support" | "website" | "wiki" | "bugs" | "discord";

/** D-028a: Discord community card (counts + invite from config). No Rich Presence, no widget. */
export interface DiscordInfo {
  inviteUrl: string;
  online: number;
  members: number;
  name: string;
}
export type FolderKind = "game" | "addons" | "logs" | "screenshots" | "config";

/** Events emitted by the core (§3.11). */
export interface EngineEvents {
  "engine-state": EngineState;
  "engine-progress": Progress;
  "game-state": { running: boolean; startedAt: number | null; exitCode?: number };
  "realm-status": RealmStatus;
  "launcher-update": LauncherUpdate;
  notice: Notice;
  /** client-art cache finished (D-032); payload = the new status */
  "client-art": ClientArtInfo;
  /** the stored settings changed (any writer: UI, tray, shell); the UI keeps its copy in sync from this */
  "settings-changed": FullSettings;
  /** the shell polled /v1/shop/notices (badge + toasts; P20.16) */
  "shop-notices": import("./shop-types").ShopNotices;
  /** the window close button / Alt+F4 was pressed while closeBehavior = "ask": the UI shows its close prompt */
  "close-requested": null;
  /** the window was maximized (true) or restored (false): the maximize button swaps its glyph */
  "window-maximized": boolean;
  /** a validated `atherion://` link opened the launcher (src-tauri/src/deeplink.rs); the UI navigates there */
  "deep-link": import("./deeplink").DeepLink;
}

/** Local client-art cache (D-032): extracted at runtime from the player's own client, never bundled. */
/** Armory 3D model service (launcher only). `unavailable` = not inside the launcher (browser dev, mock). */
export interface ModelStatus {
  state: "unavailable" | "noclient" | "idle" | "loading" | "ready" | "error";
  error: string | null;
  /** base URL of `look.glb`, or null outside the app */
  baseUrl: string | null;
}

/** Talent Builder trees of one class (bb-model `talents::ClassTalents`), read from the player's own client (D-032). */
export interface TalentTree {
  classId: number;
  /** class token, e.g. "warrior" */
  class: string;
  name: string;
  /** "reborn" = Warcraft Reborn Character Advancement, "stock" = Talent.dbc */
  source: "reborn" | "stock";
  maxLevel: number;
  /** talent points at each level (index = level) */
  budget: number[];
  tabs: TalentTab[];
}
export interface TalentTab {
  id: number;
  name: string;
  /** SpellIcon id */
  icon: number;
  background: string;
  /** in build-code order (row, column) */
  talents: TalentNode[];
}
export interface TalentNode {
  id: number;
  row: number;
  col: number;
  name: string;
  /** SpellIcon id of the first rank */
  icon: number;
  /** character level needed */
  level: number;
  /** points needed in this tab's earlier rows */
  points: number;
  /** points per rank */
  cost: number;
  /** grants an ability */
  ability: boolean;
  requires: { id: number; rank: number }[];
  ranks: { spell: number; text: string }[];
}
/** Why a rank cannot be added (talents.ts). */
export type TalentBlock =
  | { kind: "max-rank" }
  | { kind: "level"; level: number }
  | { kind: "tab-points"; points: number }
  | { kind: "requires"; id: number; rank: number }
  | { kind: "no-points" };
/** `talentData`: the trees once the client is open; until then the model service's state. */
export interface TalentData {
  state: ModelStatus["state"];
  error: string | null;
  tree: TalentTree | null;
  /** `http://bbmodel.localhost/` (icons at `spellicon/<id>.png`), null outside the app */
  baseUrl: string | null;
}

export interface ClientArtInfo {
  ready: boolean;
  running: boolean;
  files: number;
  done: number;
  total: number;
  error: string | null;
  source: string | null;
  /** base URL of the images, or null outside the app */
  baseUrl: string | null;
}

export type Unlisten = () => void;

// ---------------------------------------------------------------------------------------------
// Addendum 2026-11-11 (Kalibros reference + QoL checklist). These need P16.5 API endpoints.
// ---------------------------------------------------------------------------------------------

/** QoL settings that extend §2.8 (all sanitised like the rest). */
export interface QolSettings {
  startWithWindows: boolean;
  startMinimized: boolean;
  /** Window close button: what happens (asked once, like launchBehavior). */
  closeBehavior: "close" | "minimize" | "tray" | "ask";
  /** null = ask on first Play (Kalibros parity), then remembered in launchBehavior. */
  launchBehaviorAsked: boolean;
  limitWhilePlayingKbps: number;
  updateSchedule: { enabled: boolean; from: string; to: string };
  backgroundDownloads: boolean;
  /** "Pre-download upcoming patches automatically" (default on). */
  autoPredownload: boolean;
  /** "default" = leave Config.wtf as it is. */
  windowMode: "default" | "fullscreen" | "windowed" | "borderless";
  resolution: string;
  syncWtfBetweenPcs: boolean;
  autoUpdateAddons: boolean;
  returnToLauncherOnExit: boolean;
  fontScale: number;
  feedAutoDetect: boolean;
}

export type FullSettings = Settings & QolSettings;

export interface SavedAccount {
  name: string;
  lastUsed: number;
  avatar: string;
  active: boolean;
}

export type ClassId =
  | "warrior" | "paladin" | "hunter" | "rogue" | "priest" | "shaman" | "mage" | "warlock" | "druid";

export interface CharacterFull {
  guid: number;
  name: string;
  level: number;
  race: string;
  cls: ClassId;
  faction: "Alliance" | "Horde";
  zone: string;
  guild: string | null;
  online: boolean;
  playedSec: number;
  gold: number;
  honorKills: number;
  achievements: number;
  honor: number;
  arena: number;
  lastSeen: number;
  pendingService: CharService | null;
  itemLevel: number;
}

export type CharService = "rename" | "faction" | "race" | "customize";

export interface DeletedCharacter {
  guid: number;
  name: string;
  level: number;
  cls: ClassId;
  race: string;
  deletedAt: number;
  purgeAt: number;
}

export interface EquipmentSlot {
  slot: string;
  item: string;
  quality: "poor" | "common" | "uncommon" | "rare" | "epic" | "legendary";
  itemLevel: number;
  itemId: number;
  /** Client icon key (Interface/Icons basename, lower-kebab), drawn from client-art/icon-<key>.webp (ui-v3). */
  icon?: string;
  /** ItemDisplayInfo id for a 3D viewer (transmog already applied); absent from older bb-api builds. */
  displayId?: number;
  /** Permanent enchant (SpellItemEnchantment id), 0 = none; absent from older bb-api builds. */
  enchantId?: number;
}

/** Character customisation for a 3D viewer (indices into the client's CharSections / CharHairGeosets). */
export interface CharacterAppearance {
  skin: number;
  face: number;
  hairStyle: number;
  hairColor: number;
  facialStyle: number;
}

export interface ArmoryResult {
  name: string;
  level: number;
  race: string;
  cls: ClassId;
  guild: string | null;
  zone: string;
  itemLevel: number;
  achievementPoints: number;
  lastSeen: number;
  equipment: EquipmentSlot[];
  /** Absent from search hits beyond the first 8 and from older bb-api builds. */
  appearance?: CharacterAppearance;
  /** From the armory page (absent like `appearance`). */
  gender?: "male" | "female";
}

export type DbType = "item" | "quest" | "npc" | "spell" | "zone";

export interface DbResult {
  type: DbType;
  id: number;
  name: string;
  subtitle: string;
  quality?: EquipmentSlot["quality"];
  level?: number;
  /** Client icon key, see EquipmentSlot.icon. */
  icon?: string;
  /** Items: item_template.displayid, for the client icon (bbmodel /icon/<displayId>.png). */
  displayId?: number;
}

export interface Screenshot {
  id: string;
  file: string;
  /** local art key */
  image: string;
  takenAt: number;
  tags: string[];
  note: string;
  sizeBytes: number;
  posted: boolean;
}

export interface Friend {
  id: string;
  name: string;
  avatar: string;
  presence: "online" | "away" | "dnd" | "playing" | "offline";
  status: string;
  favorite: boolean;
  /** class slug ("hunter") when the API names the character's class; drives the avatar icon */
  cls?: string;
}

export interface ChatMessage {
  id: string;
  from: string;
  text: string;
  at: number;
  mine: boolean;
}

export interface Maintenance {
  id: string;
  title: string;
  startsAt: number;
  durationMin: number;
  message: string;
}

export interface WtfBackup {
  id: string;
  createdAt: number;
  sizeBytes: number;
  files: number;
  label: string;
  profile: ProfileId;
}

export interface AddonProfile {
  id: string;
  name: string;
  components: string[];
  active: boolean;
}

export interface AddonUpdateInfo {
  id: string;
  from: string;
  to: string;
}

export interface ErrorCodeHelp {
  code: string;
  title: string;
  fix: string;
}

export interface PatchNote {
  version: string;
  date: string;
  title: string;
  tags: ("Feature" | "Fix" | "Server" | "Client" | "Balance" | "Launcher")[];
  items: string[];
}

export interface DevFeedEntry {
  id: string;
  date: string;
  title: string;
  version: string;
}

export interface CarouselSlide {
  id: string;
  kicker: string;
  title: string;
  body: string;
  image: string;
  cta: string;
  newsId: string;
}

export interface Stats {
  tiles: { label: string; value: string; hint?: string }[];
  byClass: { label: string; value: number }[];
  byRace: { label: string; value: number }[];
  byLevelBand: { label: string; value: number }[];
}

// ---------------------------------------------------------------------------------------------
// Facade extras (real engine)
// ---------------------------------------------------------------------------------------------

/** Code of every rejection from a feature whose server side does not exist yet (P16.5/P16.6). */
export const NOT_CONNECTED = "not_connected";

/** Which server-backed features are live (P16.5 account API: accounts, realmApi, news, armory; P16.6 self-update not yet). */
export interface Connected {
  accounts: boolean;
  realmApi: boolean;
  news: boolean;
  social: boolean;
  armory: boolean;
  launcherUpdate: boolean;
  wtfSync: boolean;
  /** P20 shop (/v1/shop/*) */
  shop: boolean;
}

/** Wizard pre-fill from the shell (detected clients, library root, suggested profile folders). */
export interface WizardSuggestions {
  libraryRoot: string;
  suggested: Record<ProfileId, string>;
  clients: string[];
}

/** Feed connection test for the wizard / settings (signature-checked channel manifest). */
export interface FeedTest {
  ok: boolean;
  tokenStored: boolean;
  version: string | null;
  channel: Channel;
  offline: boolean;
  error: CommandError | null;
}

/** What's new after a launcher self-update (shell qol.rs; shown once per version). */
export interface WhatsNew {
  version: string;
  /** the version seen before (null when unknown) */
  previous: string | null;
  /** release notes (Markdown) of the installed update; null = none published / not this version */
  notes: string | null;
}

/** Seen news (`news:<id>`) and patch notes (`pn:<version>`) of the active account. */
export interface NewsSeen {
  ids: string[];
  /** false = this account has no seen list yet */
  initialized: boolean;
}

/** One game session the launcher watched (wall clock, unix ms). */
export interface PlaySession {
  start: number;
  /** null = the launcher did not see the game exit (it closed on Play): length unknown */
  end: number | null;
  profile: string;
  account: string | null;
  realm: string | null;
  /** the character that logged out during the session (account API), if known */
  character: string | null;
  crashed: boolean;
  /** the game is running in this session right now */
  running: boolean;
}

/** Play time recorded on this PC (play-sessions.json). */
export interface PlaySessions {
  /** known session lengths + the running session so far */
  totalSec: number;
  count: number;
  /** sessions without an end (length unknown) */
  unknown: number;
  /** newest first, at most 10 */
  recent: PlaySession[];
}

// P20.16 shop shapes (= the /v1/shop/* JSON)
export type * from "./shop-types";

// ---- the player's own add-ons (Interface\AddOns + WTF AddOns.txt; bb-client addons.rs)

/** One folder in Interface\AddOns with its .toc header (colour codes stripped). */
export interface AddonEntry {
  folder: string;
  /** <Folder>\<Folder>.toc exists (without it the client ignores the folder) */
  hasToc: boolean;
  title: string;
  notes: string;
  version: string;
  author: string;
  /** ## Interface: (null when missing) */
  interface: number | null;
  /** Dependencies / RequiredDeps / Dep* */
  deps: string[];
  optionalDeps: string[];
  savedVariables: string[];
  savedVariablesPerCharacter: string[];
  loadOnDemand: boolean;
  /** false: ## DefaultState: disabled */
  defaultEnabled: boolean;
  /** installed by a release (feed component or core folder): never deleted from the add-ons page */
  managed: boolean;
  /** the feed component that installed it */
  component: string | null;
  /** Interface missing or older than the game's (30300) */
  outdated: boolean;
  tooNew: boolean;
  /** required dependencies that are not installed */
  missingDeps: string[];
  /** installed add-ons that require this one */
  dependents: string[];
}

/** A character folder WTF\Account\<ACCOUNT>\<Realm>\<Name>\ and the lines of its AddOns.txt. */
export interface AddonCharacter {
  account: string;
  realm: string;
  name: string;
  /** "ACCOUNT/Realm/Name", the target sent back to addonsEnable */
  key: string;
  hasFile: boolean;
  entries: Record<string, boolean>;
}

export interface AddonCatalog {
  /** the game's Interface version (30300) */
  interface: number;
  gameRunning: boolean;
  addons: AddonEntry[];
  characters: AddonCharacter[];
}

export interface AddonEnableResult {
  /** the WTF backup made before writing */
  backup: { path: string; files: number; bytes: number };
  /** AddOns.txt files written (relative to the profile) */
  files: string[];
}

export interface AddonDeleteResult {
  folder: string;
  recycled: boolean;
  /** when the Recycle Bin was not possible: where the folder was moved inside the profile */
  movedTo: string | null;
}
