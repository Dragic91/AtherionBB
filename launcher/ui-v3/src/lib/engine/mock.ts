// Realistic in-browser mock of the launcher core (LAUNCHER.md §3.11 + addenda). Every exported
// function has the same name/signature the Tauri bridge exposes; see README.md "Mock calls".
// Nothing here touches the disk or the network.
import * as data from "./mock-data";
import { FRESH, setShopEmitter } from "./mock-shop";
import type {
  AddonCatalog,
  AddonDeleteResult,
  AddonEnableResult,
  AddonProfile,
  BugForm,
  BugReport,
  ArmoryResult,
  Bootstrap,
  CarouselSlide,
  CharacterFull,
  CharService,
  ChatMessage,
  CommandError,
  Component,
  DbResult,
  DbType,
  DeletedCharacter,
  DevFeedEntry,
  Diagnostics,
  EngineEvents,
  EngineState,
  ErrorCodeHelp,
  ExternalKey,
  FolderKind,
  FolderProbe,
  Friend,
  FullSettings,
  InstallPlan,
  LauncherUpdate,
  Maintenance,
  NewsItem,
  NewsSeen,
  Notice,
  PatchNote,
  Phase,
  PlaySessions,
  ProfileId,
  Progress,
  RealmStatus,
  Release,
  SavedAccount,
  SecondFactor,
  Screenshot,
  Session,
  SourceMode,
  Stats,
  Unlisten,
  UserAddon,
  VerifyReport,
  WhatsNew,
  WineStatus,
  WtfBackup,
} from "./types";
export { isUnread, newsSeenId, newlySeen, patchSeenId, unreadNewsCount } from "$engine/facade/qol-logic";
export { derivePredownload, goLiveCountdown, predownloadPct } from "$engine/facade/predownload-logic";
import { parseDeepLink, type DeepLink } from "$engine/facade/deeplink";
import { mockTalentTree } from "./mock-talents";
export { parseDeepLink, type DeepLink };
export { BUG_BODY, BUG_CATEGORIES, BUG_CATEGORY_LABEL, BUG_STATUS_LABEL, BUG_STATUSES, BUG_TITLE, bugFormErrors, normalizeBugReport } from "$engine/facade/bug-logic";
export type { BugField } from "$engine/facade/bug-logic";
import { bugFormErrors } from "$engine/facade/bug-logic";

export const IS_MOCK = true;
export type { DbItemDetail } from "$engine/facade";

/** Mock world-database item tooltips: a plausible record for any item id (the mock has no API). */
export async function dbItem(id: number): Promise<import("$engine/facade").DbItemDetail | null> {
  if (!id) return null;
  await wait(120);
  return {
    id,
    name: id === 16955 ? "Judgement Crown" : `Item ${id}`,
    description: null,
    quality: 4,
    itemLevel: 72,
    requiredLevel: 60,
    class: 4,
    subclass: 4,
    inventoryType: 1,
    bonding: 1,
    armor: 582,
    damage: { min: 0, max: 0, type: 0, delayMs: 0 },
    stats: [{ type: 4, value: 17 }, { type: 7, value: 20 }, { type: 32, value: 14 }],
    spells: [{ id: 101638, name: "PvE Power (+38)", trigger: 1 }],
    itemSet: 217,
    maxDurability: 100,
    sellPrice: 25990,
  };
}

// ------------------------------------------------------------------ events
type Handler<K extends keyof EngineEvents> = (payload: EngineEvents[K]) => void;
const handlers = new Map<keyof EngineEvents, Set<(p: unknown) => void>>();

export function on<K extends keyof EngineEvents>(event: K, cb: Handler<K>): Unlisten {
  let set = handlers.get(event);
  if (!set) handlers.set(event, (set = new Set()));
  const h = cb as (p: unknown) => void;
  set.add(h);
  return () => void set.delete(h);
}
function emit<K extends keyof EngineEvents>(event: K, payload: EngineEvents[K]) {
  handlers.get(event)?.forEach((h) => h(payload));
}
setShopEmitter(emit);
// mock builds only (this file is swapped in by `--mode mock`): UI tests push engine events (scripts/video-check.mjs)
if (typeof window !== "undefined") (window as unknown as { __bbMockEmit?: typeof emit }).__bbMockEmit = emit;

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clone = <T>(v: T): T => structuredClone(v);
const fail = (code: string, message: string, details?: string): CommandError => ({ code, message, details });

// ------------------------------------------------------------------ state
let settings: FullSettings = clone(data.defaultSettings);
let session: Session | null = {
  account: { id: 1, name: "THORGRIM" },
  expiresAt: "2026-12-11T20:00:00Z",
  feedToken: { channels: ["stable", "test"], expiresAt: "2026-12-11T20:00:00Z" },
  deviceName: "FORGE-PC",
  offline: false,
};
let comps: Component[] = clone(data.components);
let addonProfiles: AddonProfile[] = clone(data.addonProfiles);
let chars: CharacterFull[] = clone(data.characters);
let deleted: DeletedCharacter[] = clone(data.deletedCharacters);
let shots: Screenshot[] = clone(data.screenshots);
let backups: WtfBackup[] = clone(data.wtfBackups);
let accounts: SavedAccount[] = FRESH ? [] : clone(data.savedAccounts);
let chatLog: ChatMessage[] = clone(data.chat);
let notices: Notice[] = FRESH ? [] : [
  { id: "nt1", level: "info", title: "Release 1.2.0 is out", body: "Reborn tooltips and faster verify. 185 MB update.", at: Date.now() - 20 * 60_000, read: false },
  { id: "nt2", level: "warn", title: "Maintenance Thursday 20:00", body: "Ten-minute database backup.", at: Date.now() - 3 * 3600_000, read: false },
  { id: "nt3", level: "success", title: "Friend request accepted", body: "Hildegard is now on your friends list.", at: Date.now() - 26 * 3600_000, read: true },
];

const UPDATE_BYTES = 193_986_560;
const UPDATE_FILES = 37;
const FILES = [
  "Data/patch-BB.MPQ",
  "Data/enUS/patch-enUS-BB.MPQ",
  "Data/patch-BB-2.MPQ",
  "Interface/AddOns/Questie/Database/Corrections.lua",
  "Ascension.exe",
  "Extensions.dll",
  "Interface/AddOns/BronzebeardUI/Core.lua",
  "Data/Patch-ZZ20.MPQ",
];

let engine: EngineState = {
  profile: "pristine",
  play: "UpdateAvailable",
  installedVersion: "1.1.3",
  targetVersion: "1.2.0",
  updateBytes: UPDATE_BYTES,
  updateFiles: UPDATE_FILES,
  progress: null,
  error: null,
  blocked: null,
  gameStartedAt: null,
  lastVerifiedAt: Date.now() - 2 * 60_000,
  channel: "stable",
  installedChannel: "stable",
  predownload: null,
  // D-042: ?releaseExe=Atherion.exe makes the installed release ask for the 64-bit client (Settings preview tests)
  releaseGameExe: (() => {
    const r = typeof location !== "undefined" ? new URLSearchParams(location.search).get("releaseExe") : null;
    const exe = r === "Atherion.exe" ? "Atherion.exe" : "Ascension.exe";
    return { pristine: exe, hd: exe } as const;
  })(),
};

let realm: RealmStatus = {
  name: "Atherion - Warcraft Reborn",
  online: "online",
  playersOnline: FRESH ? 0 : 47,
  population: "Medium",
  uptimeSec: 4 * 3600 + 12 * 60,
  build: 12340,
  endpoint: { id: "lan", host: "192.168.1.40" },
  latencyMs: 2,
  dbcMatch: true,
  checkedAt: Date.now(),
};

let maintenance: Maintenance | null = {
  id: "m-thu",
  title: "Scheduled maintenance",
  startsAt: Date.now() + (1 * 3600 + 42 * 60) * 1000,
  durationMin: 10,
  message: "Realm restarts for a database backup. Characters are saved first.",
};

let launcherUpdate: LauncherUpdate = { available: true, version: "0.2.1", downloaded: true };

let timer: ReturnType<typeof setInterval> | null = null;
let frozen = false;
let repairMode = false;

function setEngine(patch: Partial<EngineState>) {
  engine = { ...engine, ...patch };
  emit("engine-state", clone(engine));
}

function stopTimer() {
  if (timer) clearInterval(timer);
  timer = null;
}

function progressAt(f: number, rate = 19.6e6): Progress {
  // f = 0..1 of the whole operation. 0–0.78 download, –0.9 verify, –0.97 apply, –1 commit.
  const phase: Phase = repairMode && f < 0.25 ? "repairing" : f < 0.78 ? "downloading" : f < 0.9 ? "verifying" : f < 0.97 ? "applying" : "committing";
  const dl = Math.min(1, f / 0.78);
  const bytesDone = Math.round(UPDATE_BYTES * dl);
  const filesDone = phase === "downloading" || phase === "repairing" ? Math.floor(UPDATE_FILES * dl * 0.92) : UPDATE_FILES;
  const left = UPDATE_BYTES - bytesDone;
  const i = Math.floor(f * 40) % FILES.length;
  return {
    phase,
    bytesDone,
    bytesTotal: UPDATE_BYTES,
    filesDone,
    filesTotal: UPDATE_FILES,
    rateBps: phase === "downloading" || phase === "repairing" ? rate : 0,
    etaSec: Math.max(1, Math.round(left / rate + (1 - f) * 8)),
    current: [FILES[i], FILES[(i + 3) % FILES.length]].slice(0, phase === "downloading" ? 2 : 1),
  };
}

let frac = 0;
function runUpdate() {
  stopTimer();
  setEngine({ play: "Updating", error: null, progress: progressAt(frac) });
  timer = setInterval(() => {
    if (frozen) return;
    const ph = engine.progress?.phase;
    const step = ph === "downloading" || ph === "repairing" ? 0.0042 : 0.009;
    frac = Math.min(1, frac + step);
    const rate = 17e6 + Math.sin(Date.now() / 900) * 3.2e6 + Math.random() * 1.4e6;
    const p = progressAt(frac, rate);
    engine.progress = p;
    emit("engine-progress", clone(p));
    if (frac >= 1) {
      stopTimer();
      repairMode = false;
      frac = 0;
      setEngine({ play: "Ready", progress: null, installedVersion: engine.targetVersion, updateBytes: 0, updateFiles: 0, lastVerifiedAt: Date.now() });
      pushNotice({ level: "success", title: "Atherion is up to date", body: `Release ${engine.targetVersion} installed and verified.` });
    }
  }, 200);
}

// ------------------------------------------------------------------ pre-download (LAUNCHER.md §3.13)
const PREDL_BYTES = 512 * 1024 * 1024;
/** The next patch, scheduled for Friday 19:00 local time two days and a bit from now. */
function predlGoLive(): number {
  const d = new Date(Date.now() + 2 * 86_400_000 + 5 * 3_600_000);
  d.setMinutes(0, 0, 0);
  return d.getTime();
}
let predlTimer: ReturnType<typeof setInterval> | null = null;
function setPredl(patch: Partial<NonNullable<EngineState["predownload"]>> | null) {
  if (patch === null) return setEngine({ predownload: null });
  const cur = engine.predownload ?? {
    version: "1.3.0",
    goLiveAt: predlGoLive(),
    phase: "available" as const,
    bytesTotal: PREDL_BYTES,
    bytesDone: 0,
    rateBps: 0,
    etaSec: 0,
    reason: null,
    message: null,
    notes: "Pre-patch: the Highmaul raid wing and the new Reborn talent rows.",
  };
  setEngine({ predownload: { ...cur, ...patch } });
}
function stopPredl() {
  if (predlTimer) clearInterval(predlTimer);
  predlTimer = null;
}
function runPredl() {
  stopPredl();
  setPredl({ phase: "downloading", reason: null, message: null });
  predlTimer = setInterval(() => {
    if (frozen || !engine.predownload) return;
    const r = 9e6 + Math.sin(Date.now() / 700) * 1.5e6;
    const done = Math.min(PREDL_BYTES, engine.predownload.bytesDone + r / 5);
    if (done >= PREDL_BYTES) {
      stopPredl();
      setPredl({ phase: "ready", bytesDone: PREDL_BYTES, rateBps: 0, etaSec: 0 });
    } else setPredl({ bytesDone: done, rateBps: r, etaSec: Math.round((PREDL_BYTES - done) / r) });
  }, 200);
}

export async function predownloadStart(): Promise<void> {
  await wait(80);
  runPredl();
}

export async function predownloadPause(): Promise<void> {
  stopPredl();
  setPredl({ phase: "paused", rateBps: 0, reason: "paused" });
}

function pushNotice(n: Omit<Notice, "id" | "at" | "read">) {
  const notice: Notice = { ...n, id: `nt${Date.now()}${Math.random()}`, at: Date.now(), read: false };
  notices = [notice, ...notices];
  emit("notice", notice);
}

// Realm ticks every 60 s while visible (§2.4); faster here so the UI feels alive.
if (typeof window !== "undefined") {
  setInterval(() => {
    if (frozen || realm.online !== "online") return;
    realm = { ...realm, playersOnline: FRESH ? 0 : Math.max(20, realm.playersOnline + Math.round(Math.random() * 4 - 2)), uptimeSec: realm.uptimeSec + 15, checkedAt: Date.now() };
    emit("realm-status", clone(realm));
  }, 15_000);
}

// ------------------------------------------------------------------ scenario control (mock only)
export type Scenario =
  | "noprofile"
  | "checking"
  | "update"
  | "downloading"
  | "paused"
  | "verifying"
  | "applying"
  | "ready"
  | "launching"
  | "playing"
  | "error"
  | "repair"
  | "blocked-login"
  | "blocked-launcher"
  | "realm-offline"
  | "signed-out"
  | "predl-available"
  | "predl-downloading"
  | "predl-paused"
  | "predl-ready";

export const scenarios: Scenario[] = [
  "noprofile", "checking", "update", "downloading", "paused", "verifying", "applying", "ready", "launching",
  "playing", "error", "repair", "blocked-login", "blocked-launcher", "realm-offline", "signed-out",
  "predl-available", "predl-downloading", "predl-paused", "predl-ready",
];

export const mockControl = {
  /** Jump to a state. `freeze` stops all timers so screenshots are stable. */
  setScenario(s: Scenario, freeze = false) {
    frozen = freeze;
    stopTimer();
    stopPredl();
    setPredl(null);
    repairMode = false;
    const base: Partial<EngineState> = { error: null, blocked: null, gameStartedAt: null, progress: null, targetVersion: "1.2.0", installedVersion: "1.1.3", updateBytes: UPDATE_BYTES, updateFiles: UPDATE_FILES };
    switch (s) {
      case "noprofile": setEngine({ ...base, play: "NoProfile", installedVersion: null }); break;
      case "checking": setEngine({ ...base, play: "Checking", progress: { ...progressAt(0), phase: "checking", rateBps: 0, filesDone: 18_204, filesTotal: 41_149, current: ["Data/common-2.MPQ"] } }); break;
      case "update": setEngine({ ...base, play: "UpdateAvailable" }); break;
      case "downloading": frac = 0.47; if (freeze) setEngine({ ...base, play: "Updating", progress: progressAt(frac, 18.4e6) }); else runUpdate(); break;
      case "paused": frac = 0.31; setEngine({ ...base, play: "Paused", progress: { ...progressAt(frac), rateBps: 0 } }); break;
      case "verifying": frac = 0.84; if (freeze) setEngine({ ...base, play: "Updating", progress: progressAt(frac) }); else runUpdate(); break;
      case "applying": frac = 0.93; if (freeze) setEngine({ ...base, play: "Updating", progress: progressAt(frac) }); else runUpdate(); break;
      case "ready": setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0, updateFiles: 0 }); break;
      case "launching": setEngine({ ...base, play: "Launching", installedVersion: "1.2.0", updateBytes: 0 }); break;
      case "playing": setEngine({ ...base, play: "GameRunning", installedVersion: "1.2.0", updateBytes: 0, gameStartedAt: Date.now() - (42 * 60 + 17) * 1000 }); break;
      case "error":
        setEngine({ ...base, play: "Error", error: { code: "BB-LOCKED", message: "Data/patch-BB.MPQ is in use by another process.", step: "applying", details: "MoveFileExW(Data/patch-BB.MPQ) failed 3× (ERROR_SHARING_VIOLATION, os error 32).\nTransaction 7c1e… rolled back: 37 entries restored.\nNothing was changed — your client is exactly release 1.1.3." } });
        break;
      case "repair": repairMode = true; frac = 0.12; setEngine({ ...base, play: "Updating", progress: progressAt(frac) }); break;
      case "blocked-login": setEngine({ ...base, play: "Blocked", blocked: "login" }); break;
      case "blocked-launcher": setEngine({ ...base, play: "Blocked", blocked: "launcher-update" }); break;
      case "realm-offline":
        realm = { ...realm, online: "offline", playersOnline: 0, uptimeSec: 0, latencyMs: null, checkedAt: Date.now() };
        emit("realm-status", clone(realm));
        setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0 });
        break;
      case "signed-out": session = null; setEngine({ ...base, play: "Blocked", blocked: "login" }); break;
      // pre-download of the next patch (1.3.0) while 1.2.0 is installed and playable
      case "predl-available": setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0, updateFiles: 0 }); setPredl({}); break;
      case "predl-downloading":
        setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0, updateFiles: 0 });
        setPredl({ bytesDone: 0.42 * PREDL_BYTES });
        if (freeze) setPredl({ phase: "downloading", rateBps: 9.4e6, etaSec: Math.round((0.58 * PREDL_BYTES) / 9.4e6) });
        else runPredl();
        break;
      case "predl-paused": setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0, updateFiles: 0 }); setPredl({ phase: "paused", bytesDone: 0.42 * PREDL_BYTES, reason: "paused" }); break;
      case "predl-ready": setEngine({ ...base, play: "Ready", installedVersion: "1.2.0", updateBytes: 0, updateFiles: 0 }); setPredl({ phase: "ready", bytesDone: PREDL_BYTES }); break;
    }
    if (s !== "realm-offline" && realm.online !== "online") {
      realm = { ...realm, online: "online", playersOnline: FRESH ? 0 : 47, uptimeSec: 15_120, latencyMs: 2 };
      emit("realm-status", clone(realm));
    }
  },
  setMaintenance(on: boolean) {
    maintenance = on ? { id: "m-thu", title: "Scheduled maintenance", startsAt: Date.now() + 102 * 60_000, durationMin: 10, message: "Realm restarts for a database backup. Characters are saved first." } : null;
  },
};

// ------------------------------------------------------------------ §3.11 commands
export async function bootstrap(): Promise<Bootstrap> {
  await wait(60);
  return {
    version: "0.2.0",
    identifier: "bronzebeard.reborn.launcher",
    settings: clone(settings),
    settingsIssues: [],
    corruptBackup: null,
    configDir: "%APPDATA%\\Bronzebeard\\Launcher",
    logDir: "%LOCALAPPDATA%\\Bronzebeard\\Launcher\\logs",
    feedConfigured: true,
    firstRun: false,
    // design review of the Linux (Wine) settings: open the mock with ?platform=linux
    platform: mockPlatform(),
  };
}

function mockPlatform(): string {
  try {
    return new URLSearchParams(globalThis.location?.search ?? "").get("platform") === "linux" ? "linux" : "windows";
  } catch {
    return "windows";
  }
}

/** Linux: invented detection result (umu-run + wine found). */
export async function wineStatus(): Promise<WineStatus> {
  await wait(120);
  const linux = mockPlatform() === "linux";
  const detected: WineStatus["detected"] = linux
    ? [
        { kind: "umu", program: "/home/you/.local/bin/umu-run", preArgs: [] },
        { kind: "wine", program: "/usr/bin/wine", preArgs: [] },
      ]
    : [];
  const pick = settings.wineRunner === "auto" ? detected[0] : detected.find((r) => r.kind === settings.wineRunner);
  return {
    supported: linux,
    detected,
    chosen: linux ? (pick ?? null) : null,
    error: linux && !pick ? { code: "no_runner", message: `the selected runner '${settings.wineRunner}' is not installed` } : null,
    defaultPrefix: "/home/you/.local/share/Bronzebeard/Launcher/wine-prefix",
  };
}

export async function settingsGet(): Promise<FullSettings> {
  return clone(settings);
}

export async function settingsSave(s: FullSettings, _base?: FullSettings, _reason?: string): Promise<FullSettings> {
  await wait(250);
  settings = clone(s);
  emit("settings-changed", clone(settings));
  return clone(settings);
}
export async function settingsPatch(p: Partial<FullSettings>): Promise<FullSettings> {
  return settingsSave({ ...settings, ...p });
}

export async function engineState(): Promise<EngineState> {
  return clone(engine);
}

export async function engineCheck(): Promise<EngineState> {
  stopTimer();
  setEngine({ play: "Checking", progress: { ...progressAt(0), phase: "checking", rateBps: 0, filesDone: 0, filesTotal: 41_149 } });
  await wait(1400);
  if (engine.installedVersion === engine.targetVersion) setEngine({ play: "Ready", progress: null, lastVerifiedAt: Date.now() });
  else setEngine({ play: "UpdateAvailable", progress: null, updateBytes: UPDATE_BYTES, updateFiles: UPDATE_FILES });
  return clone(engine);
}

export async function engineUpdate(): Promise<void> {
  frac = 0;
  runUpdate();
}

export async function enginePause(): Promise<void> {
  stopTimer();
  setEngine({ play: "Paused", progress: engine.progress ? { ...engine.progress, rateBps: 0 } : null });
}

export async function engineResume(): Promise<void> {
  runUpdate();
}

export async function engineVerify(): Promise<VerifyReport> {
  await wait(1600);
  return {
    ok: 41_146,
    modified: ["Extensions.dll"],
    missing: ["Data/patch-BB-2.MPQ"],
    toggles: ["Data/Patch-ZZ12.MPQ.DISABLED"],
    foreignMpqs: [{ path: "Data/patch-Z.MPQ", overridesDbc: false }],
  };
}

export async function engineRepair(_opts: { restoreToggles?: boolean; restoreUserEditable?: boolean } = {}): Promise<void> {
  repairMode = true;
  frac = 0;
  runUpdate();
}

/** Launch sequence §2.6. Rejects with a CommandError on a failed step. */
export async function play(_behavior?: FullSettings["launchBehavior"]): Promise<void> {
  if (engine.play !== "Ready") throw fail("BB-NOT-READY", "The client is not ready to play.");
  setEngine({ play: "Launching" });
  await wait(1800);
  setEngine({ play: "GameRunning", gameStartedAt: Date.now() });
  emit("game-state", { running: true, startedAt: engine.gameStartedAt });
}

/** Mock-only helper: pretend the game exited. */
export async function simulateGameExit(exitCode = 0): Promise<void> {
  setEngine({ play: "Ready", gameStartedAt: null });
  emit("game-state", { running: false, startedAt: null, exitCode });
  if (exitCode !== 0) pushNotice({ level: "error", title: "The game closed unexpectedly", body: `Exit code ${exitCode}. Export diagnostics to send the crash logs.` });
}

export async function profileSwitch(p: ProfileId): Promise<EngineState> {
  if (engine.play === "Updating" || engine.play === "GameRunning") throw fail("BB-BUSY", "Wait until the current operation finishes.");
  settings.activeProfile = p;
  setEngine({ profile: p });
  return engineCheck();
}

export async function channelSwitch(c: "stable" | "test", _reason?: string): Promise<EngineState> {
  settings.channel = c;
  setEngine({ channel: c, targetVersion: c === "test" ? "1.3.0-ptr.2" : "1.2.0" });
  return engineCheck();
}

export async function componentsGet(profile: ProfileId): Promise<Component[]> {
  await wait(120);
  return clone(comps.filter((c) => c.profiles.includes(profile)));
}

export async function componentsSet(ids: string[]): Promise<Component[]> {
  await wait(700);
  comps = comps.map((c) => ({ ...c, enabled: c.core || ids.includes(c.id) }));
  return clone(comps);
}

export async function userAddonsGet(): Promise<UserAddon[]> {
  return clone(data.userAddons);
}
export async function addonUpdatesGet() {
  return clone(data.addonUpdates);
}
export async function addonsUpdateAll(): Promise<void> {
  await wait(900);
}
export async function addonProfilesGet(): Promise<AddonProfile[]> {
  return clone(addonProfiles);
}
export async function addonProfileApply(id: string): Promise<AddonProfile[]> {
  await wait(500);
  addonProfiles = addonProfiles.map((p) => ({ ...p, active: p.id === id }));
  const target = addonProfiles.find((p) => p.id === id);
  if (target) comps = comps.map((c) => ({ ...c, enabled: c.core || target.components.includes(c.id) }));
  return clone(addonProfiles);
}
export async function addonProfileSave(name: string, components: string[]): Promise<AddonProfile[]> {
  addonProfiles = [...addonProfiles, { id: `ap-${Date.now()}`, name, components, active: false }];
  return clone(addonProfiles);
}

// ---- the player's own add-ons (AddOns.txt per character; mock keeps them in memory)
let userCat: AddonCatalog = clone(data.addonCatalog);
export async function addonsCatalog(): Promise<AddonCatalog> {
  await wait(150);
  return clone({ ...userCat, gameRunning: engine.play === "GameRunning" });
}
export async function addonsEnable(character: string | null, changes: { folder: string; enabled: boolean }[]): Promise<AddonEnableResult> {
  await wait(400);
  if (engine.play === "GameRunning") throw fail("game_running", "close the game first");
  const cs = userCat.characters.filter((c) => character === null || c.key === character);
  if (!cs.length) throw fail("no_character", "no character has logged in with this profile yet");
  for (const c of cs) {
    for (const ch of changes) {
      const k = Object.keys(c.entries).find((x) => x.toLowerCase() === ch.folder.toLowerCase()) ?? ch.folder;
      c.entries[k] = ch.enabled;
    }
    c.hasFile = true;
  }
  return { backup: { path: "C:\Users\you\AppData\Local\Atherion\wtf-backups\WTF-pristine-addons.zip", files: 41, bytes: 912_000 }, files: cs.map((c) => `WTF/Account/${c.key}/AddOns.txt`) };
}
export async function addonsDelete(folder: string): Promise<AddonDeleteResult> {
  await wait(300);
  if (engine.play === "GameRunning") throw fail("game_running", "close the game first");
  const a = userCat.addons.find((x) => x.folder === folder);
  if (!a || a.managed) throw fail("managed_addon", `${folder} is installed by the release`);
  userCat.addons = userCat.addons.filter((x) => x !== a);
  for (const x of userCat.addons) {
    x.dependents = x.dependents.filter((d) => d !== folder);
    if (x.deps.includes(folder)) x.missingDeps = [...new Set([...x.missingDeps, folder])];
  }
  return { folder, recycled: true, movedTo: null };
}
export * from "$engine/facade/addon-logic";
export * from "$engine/facade/game-exe-logic";

export async function openFolder(_kind: FolderKind): Promise<void> {}
export async function openExternal(_key: ExternalKey | string): Promise<void> {}

// ---- wizard (§2.2)
export async function wizardDetectClients(): Promise<{ path: string; version: string; sizeBytes: number }[]> {
  await wait(900);
  return [
    { path: "E:\\Bronzebeard\\game\\client", version: "Game client found", sizeBytes: 46_170_898_432 },
    { path: "D:\\Games\\Atherion\\Standard", version: "Game client found", sizeBytes: 45_600_000_000 },
  ];
}

export async function wizardProbeFolder(path: string, mode: SourceMode): Promise<FolderProbe> {
  await wait(500);
  const lower = path.toLowerCase();
  const checks = [
    { id: "root", label: "Not a drive root", ok: !/^[a-z]:\\?$/.test(lower) },
    { id: "system", label: "Not inside Windows, Program Files, Documents or Desktop", ok: !/(windows|program files|documents|desktop)/.test(lower) },
    { id: "onedrive", label: "Not synced by OneDrive", ok: !lower.includes("onedrive") },
    { id: "unc", label: "Local disk (no network share)", ok: !lower.startsWith("\\\\") },
    { id: "len", label: "Path shorter than 120 characters", ok: path.length > 0 && path.length < 120 },
    { id: "write", label: "Write / rename / delete probe", ok: path.length > 3 },
    { id: "link", label: "Hard links supported (seed without copying)", ok: !lower.startsWith("c:") },
  ];
  if (mode === "in-place") checks.push({ id: "coa", label: "No .coa-launcher or baseline marker", ok: !lower.includes("bronzebeard\\game\\client") });
  return {
    path,
    ok: checks.every((c) => c.ok),
    kind: mode === "full" ? "empty" : "client",
    hardLinks: checks.find((c) => c.id === "link")?.ok ?? false,
    freeBytes: 412e9,
    checks: checks.map((c) => ({ ...c, detail: c.ok ? undefined : "Choose another folder" })),
  };
}

export async function wizardPlan(mode: SourceMode, profiles: ProfileId[]): Promise<InstallPlan> {
  await wait(700);
  const hd = profiles.includes("hd") ? 9_800_000_000 : 0;
  if (mode === "full") return { filesFromSource: 0, filesToDownload: 41_149, downloadBytes: 46_170_898_432 + hd, freeBytes: 412e9, etaSec: 2_460 };
  return { filesFromSource: 41_112, filesToDownload: 37, downloadBytes: UPDATE_BYTES + hd, freeBytes: 412e9, etaSec: 12 + hd / 18e6 };
}

export async function profileCreate(mode: SourceMode, path: string, profiles: ProfileId[]): Promise<void> {
  await wait(400);
  settings.profiles = { ...settings.profiles };
  for (const p of profiles) settings.profiles[p] = { path: p === "hd" ? path + "-HD" : path, components: ["addon.bb-ui"] };
  setEngine({ play: "UpdateAvailable", installedVersion: mode === "full" ? null : "1.1.3" });
}

export async function profileUninstall(_p: ProfileId, _opts: { keepWtf: boolean; keepScreenshots: boolean; keepAddons: boolean }): Promise<void> {
  await wait(1200);
}

// ---- auth (§2.3) + saved accounts (QoL)
export async function authSession(): Promise<Session | null> {
  return clone(session);
}
/** Two-factor mock: account "TOTP" (any password of 4+ characters) asks for a code; it accepts the authenticator
 *  code 123456 and the recovery code ABCDE-FGH23 (once per page load). 5 wrong codes in a row → rate_limited. */
const MOCK_2FA = { account: "TOTP", otp: "123456", recovery: "ABCDE-FGH23" };
let mockRecoveryUsed = false;
let mockOtpFails = 0;
export async function authLogin(account: string, password: string, remember: boolean, second?: SecondFactor): Promise<Session> {
  await wait(900);
  if (!account || !password) throw fail("BB-AUTH-EMPTY", "Enter your account name and password.");
  if (password.length < 4) throw fail("BB-AUTH-401", "Account name or password is incorrect.");
  if (account.trim().toUpperCase() === MOCK_2FA.account) {
    if (!second) throw { code: "otp_required", message: "Enter your two-factor code.", status: 401 } as CommandError;
    const ok = second.otp !== undefined
      ? second.otp.replace(/\s/g, "") === MOCK_2FA.otp
      : !mockRecoveryUsed && second.recoveryCode.replace(/\s/g, "").toUpperCase() === MOCK_2FA.recovery;
    if (!ok) {
      if (++mockOtpFails >= 5) {
        mockOtpFails = 0;
        throw { code: "rate_limited", message: "Too many attempts. Try again in 60 s.", status: 429, retryAfter: 60 } as CommandError;
      }
      throw { code: "otp_required", message: "Invalid two-factor code.", status: 401, field: second.otp !== undefined ? "otp" : "recoveryCode" } as CommandError;
    }
    mockOtpFails = 0;
    if (second.recoveryCode !== undefined) mockRecoveryUsed = true;
  }
  session = {
    account: { id: 1, name: account.toUpperCase() },
    expiresAt: "2026-12-11T20:00:00Z",
    feedToken: { channels: ["stable", "test"], expiresAt: "2026-12-11T20:00:00Z" },
    deviceName: "FORGE-PC",
    offline: false,
  };
  if (remember && !accounts.some((a) => a.name === account.toUpperCase())) accounts = [{ name: account.toUpperCase(), lastUsed: Date.now(), avatar: account[0].toUpperCase(), active: true }, ...accounts.map((a) => ({ ...a, active: false }))];
  if (engine.blocked === "login") setEngine({ play: "UpdateAvailable", blocked: null });
  return clone(session);
}
export async function authRegister(account: string, email: string, password: string, confirm: string): Promise<Session> {
  await wait(900);
  if (!/^[A-Za-z0-9]{3,16}$/.test(account)) throw fail("BB-REG-NAME", "Account names are 3–16 letters or digits.");
  if (!/^\S+@\S+\.\S+$/.test(email)) throw fail("BB-REG-EMAIL", "Enter a valid email address.");
  if (password.length < 8) throw fail("BB-REG-PASS", "Use at least 8 characters.");
  if (password !== confirm) throw fail("BB-REG-MATCH", "The passwords do not match.");
  return authLogin(account, password, true);
}
export async function authLogout(): Promise<void> {
  await wait(300);
  session = null;
  setEngine({ play: "Blocked", blocked: "login" });
}
export async function accountsSaved(): Promise<SavedAccount[]> {
  return clone(accounts);
}
export async function accountSwitch(name: string): Promise<Session> {
  await wait(600);
  accounts = accounts.map((a) => ({ ...a, active: a.name === name, lastUsed: a.name === name ? Date.now() : a.lastUsed }));
  session = { ...(session ?? (await authLogin(name, "saved-session", false))), account: { id: 2, name } };
  return clone(session);
}
export async function accountForget(name: string): Promise<SavedAccount[]> {
  accounts = accounts.filter((a) => a.name !== name);
  return clone(accounts);
}
export async function accountChangePassword(_old: string, next: string): Promise<void> {
  await wait(700);
  if (next.length < 8) throw fail("BB-PASS-WEAK", "Use at least 8 characters.");
}

// ---- realm, news, content
export async function realmStatus(): Promise<RealmStatus> {
  await wait(300);
  return clone(realm);
}
export async function maintenanceGet(): Promise<Maintenance | null> {
  return clone(maintenance);
}
export async function newsGet(): Promise<NewsItem[]> {
  await wait(650);
  return clone(data.news);
}
export async function carouselGet(): Promise<CarouselSlide[]> {
  return clone(data.slides);
}
export async function patchNotesGet(): Promise<PatchNote[]> {
  await wait(300);
  return clone(data.patchNotes);
}
export async function devFeedGet(): Promise<DevFeedEntry[]> {
  return clone(data.devFeed);
}
export async function releasesGet(): Promise<Release[]> {
  await wait(250);
  return clone(data.releases);
}
/** §3.9 client-side pin / rollback to an older release. */
export async function rollbackTo(version: string): Promise<void> {
  settings.pinnedVersion = version;
  setEngine({ targetVersion: version, play: "UpdateAvailable", updateBytes: 22_020_096, updateFiles: 9 });
}
export async function unpinVersion(): Promise<void> {
  settings.pinnedVersion = null;
  await engineCheck();
}

// ---- launcher self-update (§2.11)
export async function launcherCheck(): Promise<LauncherUpdate> {
  await wait(800);
  return clone(launcherUpdate);
}
export async function launcherInstall(): Promise<void> {
  await wait(1500);
  launcherUpdate = { available: false, version: null, downloaded: false };
}
export const launcherReleaseNotes = "- Battle.net-style game rail with realm status and channel picker\n- Saved accounts with quick switch\n- WTF backup and restore\n- Faster news loading and offline cache";

// ---- what's new, unread markers, play time (shell qol.rs)
const MOCK_Q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
// shown only on request (?dialog=whats-new or ?whatsnew=1), as after a real self-update
let whatsNew: WhatsNew | null =
  MOCK_Q.get("dialog") === "whats-new" || MOCK_Q.has("whatsnew")
    ? { version: "0.4.0", previous: "0.3.0", notes: ["### New", "- **What's new** after every launcher update", "- Unread markers on news and patch notes", "- Play time and recent sessions on the Stats page", "", "### Fixed", "- The Shop badge no longer flickers after a delivery"].join("\n") }
    : null;
// ?deeplink=atherion://armory/Thorgrim acts like a launcher started from that link (cold start); the same rules as
// the shell (an invalid link is ignored). UI tests can push a running-window link with window.__bbMockEmit("deep-link", …).
let pendingLink: DeepLink | null = MOCK_Q.get("deeplink") ? parseDeepLink(MOCK_Q.get("deeplink")!) : null;
if (MOCK_Q.get("deeplink") && !pendingLink) console.warn("deep link ignored", MOCK_Q.get("deeplink"));
export async function deepLinkTake(): Promise<DeepLink | null> {
  const l = pendingLink;
  pendingLink = null;
  return l;
}
export async function whatsNewGet(): Promise<WhatsNew | null> {
  return clone(whatsNew);
}
export async function whatsNewDismiss(): Promise<void> {
  whatsNew = null;
}
let seenIds = FRESH ? [] : ["news:n-maint", "pn:1.1.3"];
export async function newsSeenGet(): Promise<NewsSeen> {
  return { ids: [...seenIds], initialized: !FRESH };
}
export async function newsSeenMark(ids: string[]): Promise<void> {
  seenIds = [...new Set([...seenIds, ...ids])];
}
const MIN = 60_000;
export async function playSessionsGet(): Promise<PlaySessions> {
  await wait(200);
  if (FRESH) return { totalSec: 0, count: 0, unknown: 0, recent: [] };
  const t = data.NOW;
  const s = (agoMin: number, lenMin: number | null, character: string | null, extra: Partial<PlaySessions["recent"][number]> = {}) => ({
    start: t - agoMin * MIN, end: lenMin === null ? null : t - (agoMin - lenMin) * MIN, profile: "pristine", account: "THORGRIM",
    realm: "Atherion", character, crashed: false, running: false, ...extra,
  });
  const recent = [
    s(95, 87, "Thorgrim"),
    s(26 * 60, 132, "Emberly"),
    s(30 * 60, 41, "Hildra", { crashed: true }),
    s(2 * 1440, null, null),
    s(2 * 1440 + 300, 214, "Brannoc", { profile: "hd" }),
    s(3 * 1440, 64, "Thorgrim"),
    s(4 * 1440, 18, null, { realm: null }),
    s(5 * 1440, 176, "Thorgrim"),
    s(6 * 1440, 95, "Kazrek"),
    s(8 * 1440, 251, "Thorgrim"),
  ];
  const known = recent.reduce((a, x) => a + (x.end === null ? 0 : (x.end - x.start) / 1000), 0);
  return { totalSec: Math.round(known + 61 * 3600), count: 37, unknown: 2, recent };
}

// ---- notifications
export async function noticesGet(): Promise<Notice[]> {
  return clone(notices);
}
export async function noticesMarkRead(): Promise<void> {
  notices = notices.map((n) => ({ ...n, read: true }));
}

// ---- diagnostics (§2.12) + support QoL
export async function diagnosticsGet(): Promise<Diagnostics> {
  await wait(700);
  return clone(data.diagnostics);
}
export async function diagnosticsExport(): Promise<string> {
  await wait(1400);
  return "C:\\Users\\you\\Desktop\\Atherion-diagnostics-20261111-2042.zip";
}
export async function diagnosticsSummary(): Promise<string> {
  return [
    "Atherion launcher 0.2.0 (stable)",
    `Client ${engine.installedVersion ?? "none"} · profile ${engine.profile} · state ${engine.play}`,
    `Realm ${realm.online} · ${realm.playersOnline} players · ${realm.endpoint.id} ${realm.endpoint.host}`,
    "Feed feed.bronzebeard.lan · signature OK · journal clean",
    "Windows 11 Pro 26300 · Ryzen 7 7800X3D · 32 GB · RTX 4070 581.42",
    "Disk D: 412 GB free · hard links OK",
  ].join("\n");
}
export async function errorHelp(code: string): Promise<ErrorCodeHelp | null> {
  return data.errorCodes.find((e) => e.code === code) ?? null;
}
export async function errorCodesGet(): Promise<ErrorCodeHelp[]> {
  return clone(data.errorCodes);
}
export async function clearWdbCache(): Promise<{ freedBytes: number }> {
  await wait(600);
  return { freedBytes: 148_000_000 };
}

// ---- WTF backup / restore (QoL)
export async function wtfBackupsGet(): Promise<WtfBackup[]> {
  return clone(backups);
}
export async function wtfBackupCreate(label: string): Promise<WtfBackup[]> {
  await wait(900);
  backups = [{ id: `w${Date.now()}`, createdAt: Date.now(), sizeBytes: 4_820_000, files: 414, label: label || "Manual backup", profile: engine.profile }, ...backups];
  return clone(backups);
}
export async function wtfRestore(_id: string): Promise<void> {
  if (engine.play === "GameRunning") throw fail("BB-GAME-RUNNING", "Close the game before restoring settings.");
  await wait(1100);
}

// ---- account content (Kalibros parity)
export async function charactersGet(): Promise<CharacterFull[]> {
  await wait(500);
  return clone(chars);
}
export async function deletedCharactersGet(): Promise<DeletedCharacter[]> {
  return clone(deleted);
}
export async function characterService(guid: number, service: CharService): Promise<CharacterFull[]> {
  await wait(600);
  const c = chars.find((x) => x.guid === guid);
  if (c?.online) throw fail("BB-CHAR-ONLINE", `${c.name} is online. Log out first.`);
  chars = chars.map((x) => (x.guid === guid ? { ...x, pendingService: service } : x));
  return clone(chars);
}
export async function characterDelete(guid: number): Promise<void> {
  const c = chars.find((x) => x.guid === guid);
  if (!c) return;
  if (c.online) throw fail("BB-CHAR-ONLINE", `${c.name} is online. Log out first.`);
  chars = chars.filter((x) => x.guid !== guid);
  deleted = [{ guid, name: c.name, level: c.level, cls: c.cls, race: c.race, deletedAt: Date.now(), purgeAt: Date.now() + 30 * 86_400_000 }, ...deleted];
}
export async function characterRestore(guid: number): Promise<void> {
  const d = deleted.find((x) => x.guid === guid);
  if (!d) return;
  deleted = deleted.filter((x) => x.guid !== guid);
  const orig = data.characters.find((c) => c.guid === guid);
  chars = [...chars, orig ?? { guid, name: d.name, level: d.level, race: d.race, cls: d.cls, faction: "Alliance", zone: "Dun Morogh", guild: null, online: false, playedSec: 9_000, gold: 1, honorKills: 0, achievements: 1, honor: 0, arena: 0, lastSeen: Date.now(), pendingService: null, itemLevel: 8 }];
}
// unstuck: offline only, 30 min per character (bb-api accounts.unstuck_cooldown_secs)
const unstuckAt = new Map<number, number>();
export async function characterUnstuck(guid: number): Promise<{ zone: string | null }> {
  await wait(500);
  const c = chars.find((x) => x.guid === guid);
  if (!c) throw fail("not_found", "Not found");
  if (c.online) throw fail("character_online", "Leave the game (log out to the login screen) first");
  const left = (unstuckAt.get(guid) ?? 0) + 1_800_000 - Date.now();
  if (left > 0) throw fail("cooldown", `Unstuck was used for this character recently; try again in ${Math.ceil(left / 60_000)} min`);
  unstuckAt.set(guid, Date.now());
  const home = c.faction === "Horde" ? "Orgrimmar" : "Ironforge";
  chars = chars.map((x) => (x.guid === guid ? { ...x, zone: home } : x));
  return { zone: home };
}

// bug reports (bb-api POST /v1/bugs, GET /v1/bugs/mine): same checks, 5 per hour, invented sample history
const DAY = 86_400_000;
let bugs: BugReport[] = FRESH
  ? []
  : [
      { id: 41, category: "quest", title: "Hogger does not respawn after the escort", body: "Waited 20 minutes at the camp in Elwynn Forest.", character: "Thorgrim", zone: "Elwynn Forest", status: "confirmed", staffNote: "Reproduced. Fix planned for the next patch.", source: "launcher", diagnosticsAttached: false, createdAt: new Date(Date.now() - 2 * DAY).toISOString(), updatedAt: new Date(Date.now() - DAY).toISOString() },
      { id: 27, category: "launcher", title: "Repair stops at 99 %", body: "Repair of the Standard profile stopped at 99 % twice.", character: null, zone: null, status: "fixed", staffNote: "Fixed in launcher 0.5.8.", source: "launcher", diagnosticsAttached: true, createdAt: new Date(Date.now() - 9 * DAY).toISOString(), updatedAt: new Date(Date.now() - 4 * DAY).toISOString() },
      { id: 19, category: "item", title: "Tooltip shows the wrong armor value", body: "Chestplate of the Forge shows 312 armor, the character sheet 298.", character: "Elyndra", zone: "Ironforge", status: "wontfix", staffNote: "Matches the live game.", source: "web", diagnosticsAttached: false, createdAt: new Date(Date.now() - 20 * DAY).toISOString(), updatedAt: new Date(Date.now() - 18 * DAY).toISOString() },
    ];
const bugTimes: number[] = [];
export async function bugReportSubmit(f: BugForm, attachDiagnostics: boolean): Promise<{ id: number }> {
  const first = Object.entries(bugFormErrors(f))[0];
  if (first) throw fail("invalid_input", first[1], first[0]);
  await wait(600);
  const now = Date.now();
  while (bugTimes.length && now - bugTimes[0] > 3_600_000) bugTimes.shift();
  if (bugTimes.length >= 5) throw fail("rate_limited", "Too many reports in a short time. Try again in an hour.");
  bugTimes.push(now);
  const c = f.characterGuid ? chars.find((x) => x.guid === f.characterGuid) : undefined;
  const id = Math.max(50, ...bugs.map((b) => b.id)) + 1;
  bugs = [{ id, category: f.category || "other", title: f.title.trim(), body: f.body.trim(), character: c?.name ?? null, zone: f.zone?.trim() || c?.zone || null, status: "open", staffNote: null, source: "launcher", diagnosticsAttached: attachDiagnostics, createdAt: new Date(now).toISOString(), updatedAt: new Date(now).toISOString() }, ...bugs];
  return { id };
}
export async function bugReportsMine(): Promise<BugReport[]> {
  await wait(300);
  return bugs;
}

export async function statsGet(): Promise<Stats> {
  await wait(400);
  const totalPlayed = chars.reduce((a, c) => a + c.playedSec, 0);
  const gold = chars.reduce((a, c) => a + c.gold, 0);
  const count = (key: (c: CharacterFull) => string) => {
    const m = new Map<string, number>();
    chars.forEach((c) => m.set(key(c), (m.get(key(c)) ?? 0) + 1));
    return [...m].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
  };
  const band = (l: number) => (l >= 60 ? "60" : l >= 50 ? "50–59" : l >= 40 ? "40–49" : l >= 30 ? "30–39" : l >= 20 ? "20–29" : "1–19");
  const most = [...chars].sort((a, b) => b.playedSec - a.playedSec)[0];
  const rich = [...chars].sort((a, b) => b.gold - a.gold)[0];
  return {
    tiles: [
      { label: "Characters", value: String(chars.length) },
      { label: "Time played", value: `${Math.round(totalPlayed / 3600)} h`, hint: `${Math.round(totalPlayed / 86400)} days` },
      { label: "Total gold", value: `${gold.toLocaleString("en-US")} g` },
      { label: "Level 60", value: String(chars.filter((c) => c.level === 60).length) },
      { label: "Average level", value: (chars.reduce((a, c) => a + c.level, 0) / Math.max(1, chars.length)).toFixed(1) },
      { label: "Honorable kills", value: chars.reduce((a, c) => a + c.honorKills, 0).toLocaleString("en-US") },
      { label: "Achievements", value: String(chars.reduce((a, c) => a + c.achievements, 0)) },
      { label: "Most played", value: most?.name ?? "—", hint: most ? `${Math.round(most.playedSec / 3600)} h` : undefined },
      { label: "Richest", value: rich?.name ?? "—", hint: rich ? `${rich.gold.toLocaleString("en-US")} g` : undefined },
      { label: "Guilds", value: String(new Set(chars.map((c) => c.guild).filter(Boolean)).size) },
      { label: "Online now", value: String(chars.filter((c) => c.online).length) },
      { label: "Account age", value: "74 days" },
    ],
    byClass: count((c) => c.cls[0].toUpperCase() + c.cls.slice(1)),
    byRace: count((c) => c.race),
    byLevelBand: ["60", "50–59", "40–49", "30–39", "20–29", "1–19"].map((label) => ({ label, value: chars.filter((c) => band(c.level) === label).length })),
  };
}

export async function armorySearch(q: string): Promise<ArmoryResult[]> {
  await wait(450);
  const s = q.trim().toLowerCase();
  return clone(data.armory.filter((a) => !s || [a.name, a.guild ?? "", a.race, a.cls, a.zone].some((v) => v.toLowerCase().includes(s))));
}

export async function dbSearch(q: string, type: DbType | "all"): Promise<DbResult[]> {
  await wait(380);
  const s = q.trim().toLowerCase();
  let r = data.dbResults.filter((d) => type === "all" || d.type === type);
  if (s) r = r.filter((d) => d.name.toLowerCase().includes(s) || String(d.id) === s);
  else if (type === "all") r = r.filter((d) => d.quality === "legendary");
  return clone(r);
}

export async function screenshotsGet(): Promise<Screenshot[]> {
  await wait(300);
  return clone(shots);
}
export async function screenshotUpdate(id: string, patch: Partial<Pick<Screenshot, "tags" | "note" | "file">>): Promise<Screenshot[]> {
  shots = shots.map((s) => (s.id === id ? { ...s, ...patch } : s));
  return clone(shots);
}
export async function screenshotPost(id: string, _description: string): Promise<Screenshot[]> {
  await wait(700);
  shots = shots.map((s) => (s.id === id ? { ...s, posted: true } : s));
  return clone(shots);
}

// ---- social (Stage 1 optional, P16.5)
export async function friendsGet(): Promise<Friend[]> {
  await wait(200);
  return FRESH ? [] : clone(data.friends);
}
export async function chatGet(_friendId: string): Promise<ChatMessage[]> {
  return clone(chatLog);
}
export async function chatSend(_friendId: string, text: string): Promise<ChatMessage[]> {
  chatLog = [...chatLog, { id: `c${Date.now()}`, from: "me", text, at: Date.now(), mine: true }];
  return clone(chatLog);
}
export async function presenceSet(_p: Friend["presence"]): Promise<void> {}

// ---- tray (rendered natively by src-tauri; the UI shows a preview in Settings)
export const trayMenu = ["Play Atherion", "Standard ▸ Ultra-HD", "Pause updates", "Check for updates", "Open launcher", "Quit"];

// ---- window
export async function windowAction(_a: "minimize" | "toggleMaximize" | "close" | "hide" | "quit"): Promise<void> {}
export async function windowIsMaximized(): Promise<boolean> {
  return false;
}

// ---- Discord community card (D-028a). Invite URL comes from config; empty → card hidden.
export async function discordGet(): Promise<import("./types").DiscordInfo> {
  await wait(350);
  if (FRESH) return { inviteUrl: "", online: 0, members: 0, name: "Atherion Community" };
  return { inviteUrl: "https://discord.gg/atherion-example", online: 214, members: 1_386, name: "Atherion Community" };
}

// ---- facade extras (real engine has these too; see launcher/engine-ts/src/facade)
export * from "./types";
/** Mock: every server-backed feature pretends to be live. */
export const connected: import("./types").Connected = { accounts: true, realmApi: true, news: true, social: true, armory: true, launcherUpdate: true, wtfSync: true, shop: true };
export const NOT_CONNECTED_TEXT: Record<keyof import("./types").Connected, string> = { accounts: "", realmApi: "", news: "", social: "", armory: "", launcherUpdate: "", wtfSync: "", shop: "" };
export async function feedConnect(feedUrl: string, _token?: string): Promise<import("./types").FeedTest> {
  await wait(900);
  const ok = /^https?:\/\//.test(feedUrl);
  return { ok, tokenStored: true, version: ok ? "1.2.0" : null, channel: "stable", offline: false, error: ok ? null : { code: "invalid_input", message: "The address must start with https://" } };
}
export async function wizardSuggestions(): Promise<import("./types").WizardSuggestions> {
  return { libraryRoot: "D:\Games\Atherion", suggested: { pristine: "D:\Games\Atherion\Standard", hd: "D:\Games\Atherion\Ultra-HD" }, clients: ["E:\Bronzebeard\game\client"] };
}
/** Mock: no client data outside the launcher, so the armory's 3D view shows its neutral placeholder. */
export async function modelStatus(_start = false): Promise<import("./types").ModelStatus> {
  return { state: "unavailable", error: null, baseUrl: null };
}
/** Mock: invented Talent Builder trees (mock-talents.ts); the app reads the real ones from the player's client. */
export async function talentData(classId: number): Promise<import("./types").TalentData> {
  await wait(120);
  const tree = mockTalentTree(classId);
  return tree ? { state: "ready", error: null, tree, baseUrl: null } : { state: "error", error: "unknown class", tree: null, baseUrl: null };
}
export * from "$engine/facade/talents";
/** Mock: the dev server serves static/client-art itself (no runtime cache). */
export async function clientArtStatus(): Promise<import("./types").ClientArtInfo> {
  return { ready: false, running: false, files: 0, done: 0, total: 0, error: null, source: null, baseUrl: null };
}
export async function clientArtExtract(): Promise<import("./types").ClientArtInfo> {
  return clientArtStatus();
}

// ---- P20.16 shop (mock /v1/shop/*: mock-shop.ts) + the shared shop rules
export * from "./mock-shop";
export * from "$engine/facade/shop-logic";
