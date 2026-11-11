// Types of everything the Rust shell sends to the UI (LAUNCHER.md §3.11). Field names are the
// exact camelCase JSON the commands return. No framework code here.

export type ProfileId = "pristine" | "hd";
export type Channel = "stable" | "test";

export interface CommandError {
  code: string;
  message: string;
}

export interface ProfileCfg {
  path: string;
  components: string[];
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
  language: "en";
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
}

/** `engine_state` snapshot. */
export interface EngineSnapshot {
  op: OpInfo | null;
  progress: Progress | null;
  game: GameInfo | null;
  lastExit: GameExit | null;
  resumable: { kind: OpKind; profile: ProfileId } | null;
  bandwidthKbps: number;
  activeProfile: ProfileId;
  profiles: ProfileStatus[];
}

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

// ---- P16.5 (server API) shapes, stubbed until server/api exists
export interface Session {
  account: { id: number; name: string };
  expiresAt: string;
}
export interface NewsItem {
  id: string;
  date: string;
  category: "release" | "maintenance" | "news";
  title: string;
  body: string;
  url?: string;
}
export interface Character {
  name: string;
  level: number;
  race: number;
  class: number;
  online: boolean;
}
