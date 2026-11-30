// UI-facing facade over the real launcher engine (`$engine/facade`). One flat module of async
// functions + `on(event, cb)`, the surface a launcher UI codes against (first written as ui-v2's
// mock interface; the names and signatures are that mock's, so a UI swaps mock ↔ real in one line).
//
// Everything that exists on this PC is REAL (src-tauri commands → bb-client): settings, Play,
// update/pause/resume/repair/verify, profiles, wizard (detect, probe, plan, create), channels,
// version history + rollback, components/addon sets, user addons, WTF backup/restore, cache,
// diagnostics + log tail, autostart, tray preview, window controls, realm TCP probe, Discord invite.
// P16.5 (account API, server/api via src-tauri/src/account.rs) is REAL too: sign-in + DPAPI session,
// saved accounts / quick switch, characters + services, stats, armory, world DB, news / patch notes /
// dev feed / carousel, API realm status (TCP probe fallback), friend lists + presence.
//
// What still has no server part (chat, screenshot posting, P16.6 launcher self-update, WTF sync)
// is a clearly marked STUB: lists come back empty, actions reject with code `not_connected` and a
// plain sentence, and `connected` says which features are live. When the account API is
// unreachable, its lists come back empty as well. Nothing here invents data.
import { get } from "svelte/store";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWindow } from "@tauri-apps/api/window";
import * as raw from "../index";
import type * as R from "../types";
import type {
  AddonCatalog,
  WineStatus,
  AddonDeleteResult,
  AddonEnableResult,
  AddonProfile,
  BugForm,
  BugReport,
  AddonUpdateInfo,
  ArmoryResult,
  BlockedReason,
  Bootstrap,
  CarouselSlide,
  CharacterFull,
  CharService,
  TalentData,
  ChatMessage,
  ClassId,
  CommandError,
  Component,
  ClientArtInfo,
  ModelStatus,
  Connected,
  DbResult,
  DbType,
  DeletedCharacter,
  DevFeedEntry,
  DiagCheck,
  Diagnostics,
  DiscordInfo,
  EngineEvents,
  EquipmentSlot,
  EngineState,
  ErrorCodeHelp,
  ExternalKey,
  FeedTest,
  FolderCheck,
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
  PlayState,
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
  WizardSuggestions,
  WtfBackup,
} from "./types";
import { NOT_CONNECTED } from "./types";
import { changedKeys, hh, noticeWanted, toFull, wtfBackupProfile } from "./settings-map";
export { changedKeys, toFull } from "./settings-map";
export { isUnread, newsSeenId, newlySeen, patchSeenId, unreadNewsCount } from "./qol-logic";
export { derivePredownload, goLiveCountdown, predownloadPct } from "./predownload-logic";
import { derivePredownload } from "./predownload-logic";
export { parseDeepLink, type DeepLink } from "./deeplink";
export { BUG_BODY, BUG_CATEGORIES, BUG_CATEGORY_LABEL, BUG_STATUS_LABEL, BUG_STATUSES, BUG_TITLE, bugFormErrors, normalizeBugReport } from "./bug-logic";
export type { BugField } from "./bug-logic";
import { bugFormErrors, normalizeBugReport } from "./bug-logic";
export * from "./addon-logic";
export * from "./game-exe-logic";

export * from "./types";

/** false: this is the real engine (a UI hides its mock controls). */
export const IS_MOCK = false;

/** Server-backed features that are live. Flip each one when its P16.5 / P16.6 part lands. */
export const connected: Connected = {
  accounts: true,
  realmApi: true,
  news: true,
  // friend lists + presence come from the API (in-game lists, UNVERIFIED with real friend data); chat / posting do not exist
  social: false,
  armory: true,
  launcherUpdate: true,
  wtfSync: false,
  shop: true,
};

/** Plain-language "not connected yet" line per feature, for empty states and banners. */
export const NOT_CONNECTED_TEXT: Record<keyof Connected, string> = {
  accounts: "The Atherion account server is not reachable. The launcher keeps working offline with the stored session or this PC's device token.",
  realmApi: "The realm status API is not reachable; the launcher only checks that the login and world ports answer.",
  news: "The news service is not reachable. Release notes from the update feed are shown under Patch Notes.",
  social: "Your characters' in-game friend lists and who is online are shown here. Chat and posting have no server part yet.",
  armory: "The Armory / World Database API is not reachable right now.",
  launcherUpdate: "Launcher self-update arrives with the signed installer (P16.6). This build does not update itself yet.",
  wtfSync: "Settings sync between PCs arrives with the private feed's upload side (P16.5). Local backups work now.",
  shop: "The shop service is not reachable on the account server yet.",
};

const REALM_NAME = "Atherion - Warcraft Reborn";

function notConnected(feature: keyof Connected): CommandError {
  return { code: NOT_CONNECTED, message: NOT_CONNECTED_TEXT[feature] };
}
const err = (e: unknown): CommandError => raw.asError(e);

// ------------------------------------------------------------------ mock-only names (no-ops)
export type Scenario = string;
export const scenarios: Scenario[] = [];
export const mockControl = {
  setScenario(_s: Scenario, _freeze = false) {},
  setMaintenance(_on: boolean) {},
};
export async function simulateGameExit(_exitCode = 0): Promise<void> {}
/** mock-only shop control (ui-v3 mock: ?shop=<scenario>); no-op here */
export const mockShop = { setScenario(_s: string, _freeze = false) {}, deliverNow() {} };

// ------------------------------------------------------------------ events
type Handler<K extends keyof EngineEvents> = (payload: EngineEvents[K]) => void;
const handlers = new Map<keyof EngineEvents, Set<(p: unknown) => void>>();

export function on<K extends keyof EngineEvents>(event: K, cb: Handler<K>): Unlisten {
  let set = handlers.get(event);
  if (!set) handlers.set(event, (set = new Set()));
  const h = cb as (p: unknown) => void;
  set.add(h);
  void ensureStarted();
  return () => void set.delete(h);
}
function emit<K extends keyof EngineEvents>(event: K, payload: EngineEvents[K]) {
  handlers.get(event)?.forEach((h) => h(payload));
}

// settings mapping (toFull / toRaw / changedKeys): ./settings-map.ts (pure, unit-tested in engine-ts/test/)

function currentRaw(): R.Settings {
  const s = get(raw.settings);
  if (!s) throw { code: "no_tauri", message: "the launcher engine is not running" } as CommandError;
  return s;
}

// ------------------------------------------------------------------ start + derived engine state
let started: Promise<void> | null = null;
let launching = false;
let gameSeenAt: number | null = null;
let pendingHd: string | null = null;
let notices: Notice[] = [];
let lastEmitted = "";

function ensureStarted(): Promise<void> {
  if (!started) started = start();
  return started;
}

async function start(): Promise<void> {
  if (!raw.inTauri) return;
  await raw.startEngine();
  for (const s of [raw.settings, raw.snapshot, raw.check, raw.progress, raw.lastError, raw.predownloadProgress]) {
    (s as { subscribe: (f: () => void) => void }).subscribe(() => pushState());
  }
  // every stored-settings change (UI save, tray profile switch, shell) reaches the UI's copy, so no screen keeps
  // showing an old value and no later save can send one back (P16.6 channel bug)
  raw.settings.subscribe((st) => {
    if (st) emit("settings-changed", toFull(st));
  });
  raw.progress.subscribe((p) => {
    if (p) emit("engine-progress", mapProgress(p));
  });
  // a pre-download finished / stopped: re-check so `scheduled` (complete, bytes on disk) is current
  raw.predownloadEvent.subscribe((ev) => {
    if (ev && ev.event !== "started") void raw.checkNow();
  });
  await listen<R.GameEvent>("game-state", (e) => {
    const g = e.payload;
    if (g.state === "running") {
      gameSeenAt = Date.now();
      emit("game-state", { running: true, startedAt: gameSeenAt });
    } else {
      gameSeenAt = null;
      const code = g.exit.crashed ? (g.exit.exitCode ?? 1) || 1 : 0;
      emit("game-state", { running: false, startedAt: null, exitCode: code });
    }
    pushState();
  });
  await listen("close-requested", () => emit("close-requested", null));
  await listen<import("./deeplink").DeepLink>("deep-link", (e) => emit("deep-link", e.payload));
  {
    const w = getCurrentWindow();
    let max: boolean | null = null;
    await w.onResized(async () => {
      const m = await w.isMaximized().catch(() => false);
      if (m !== max) emit("window-maximized", (max = m));
    });
  }
  await listen<R.ClientArtStatus>("client-art", (e) => emit("client-art", { ...e.payload }));
  await listen<R.Notice>("notice", (e) => {
    // "Notify me about new releases and maintenance" off: release notices are dropped (the Play button still shows the update)
    if (!noticeWanted(e.payload.kind, get(raw.settings)?.notifyOnRelease ?? true)) return;
    const n = mapNotice(e.payload);
    if (n) pushNotice(n);
  });
  await listen<R.EngineEvent>("engine-state", (e) => {
    const p = e.payload;
    if (p.event === "finished") {
      pushNotice({ level: "success", title: p.kind === "repair" ? "Repair finished" : "Atherion is up to date", body: `Release ${p.result.version} installed and verified (${raw.fmtBytes(p.result.downloadBytes)} downloaded, ${p.result.seedFiles} files copied from your client).` });
      void raw.checkNow();
      if (p.kind === "install" && p.profile === "pristine" && pendingHd) {
        const hd = pendingHd;
        pendingHd = null;
        // second profile: "full" mode, unchanged files are hard-linked from Standard (launcher-managed sibling)
        void raw.wizard.createProfile("hd", hd, "full").catch((x) => pushNotice({ level: "error", title: "Ultra-HD profile not created", body: err(x).message }));
      }
    } else if (p.event === "failed" && p.error.code !== "paused") {
      pushNotice({ level: "error", title: `${p.kind[0].toUpperCase()}${p.kind.slice(1)} failed`, body: p.error.message });
    }
  });
  if (get(raw.settings)?.profiles[get(raw.settings)!.activeProfile]) void raw.checkNow();
  void pollRealm();
  setInterval(pollRealm, 60_000);
  void raw.app.trayMenu().then((m) => (trayMenu = m)).catch(() => {});
  await listen<R.LauncherUpdateInfo>("launcher-update", (e) => emit("launcher-update", mapLauncherUpdate(e.payload)));
  await listen<import("./shop-types").ShopNotices>("shop-notices", (e) => emit("shop-notices", e.payload));
}

function mapProgress(p: R.Progress): Progress {
  const phase: Phase = p.phase === "done" ? "committing" : p.phase;
  return { ...p, phase, etaSec: p.etaSec ?? 0, current: p.current ?? [] };
}

function blockedOf(code: string): BlockedReason | null {
  if (code === "login_required") return "login";
  if (code === "launcher_update_required") return "launcher-update";
  if (code === "no_feed" || code === "feed_unreachable") return "feed-unreachable";
  return null;
}

/** The current EngineState, derived from the raw stores (§2.6 Play state machine in ../play.ts). */
export function deriveState(): EngineState {
  const s = get(raw.settings);
  const snap = get(raw.snapshot);
  const channel = (s?.channel ?? "stable") as EngineState["channel"];
  // a check result for the other channel (finished after a switch) says nothing about this one
  const c0 = get(raw.check);
  const c = c0 && c0.release.channel === channel ? c0 : null;
  const p = get(raw.progress);
  const ps = get(raw.playState);
  const profile = (s?.activeProfile ?? "pristine") as ProfileId;
  const prof = snap?.profiles.find((x) => x.id === profile) ?? null;
  let play = ps.id as PlayState;
  let blocked: BlockedReason | null = null;
  let error: CommandError | null = ps.error ? { code: ps.error.code, message: ps.error.message } : null;
  if (play === "Blocked") {
    blocked = blockedOf(ps.error?.code ?? "");
    if (!blocked) play = "Error";
  }
  if (launching && play === "Ready") play = "Launching";
  // Ready/UpdateAvailable computed from the other channel's check: wait for this channel's result
  if (c0 && !c && (play === "Ready" || play === "UpdateAvailable")) play = "Checking";
  if (play === "GameRunning" && gameSeenAt === null) gameSeenAt = Date.now();
  if (play !== "GameRunning" && play !== "Launching") gameSeenAt = snap?.game ? gameSeenAt : null;
  if (play !== "Error" && play !== "Blocked") error = null;
  const installed = prof?.installedVersion ?? null;
  return {
    profile,
    play,
    installedVersion: installed,
    targetVersion: c?.release.version ?? installed,
    updateBytes: c?.needsUpdate ? c.downloadBytes : 0,
    updateFiles: c?.needsUpdate ? c.add.length + c.replace.length : 0,
    progress: snap?.op && p ? mapProgress(p) : null,
    error,
    blocked,
    gameStartedAt: play === "GameRunning" ? gameSeenAt : null,
    lastVerifiedAt: prof?.updatedAt ? Date.parse(prof.updatedAt) : null,
    channel,
    installedChannel: (prof?.channel ?? null) as EngineState["installedChannel"],
    predownload: derivePredownload(c?.scheduled, snap?.predownload, get(raw.predownloadProgress), profile),
    releaseGameExe: Object.fromEntries((snap?.profiles ?? []).filter((x) => x.releaseGameExe).map((x) => [x.id, x.releaseGameExe])),
  };
}

function pushState() {
  const st = deriveState();
  const { progress: _p, ...key } = st;
  const k = JSON.stringify(key);
  if (k === lastEmitted) return;
  lastEmitted = k;
  emit("engine-state", st);
}

function pushNotice(n: Omit<Notice, "id" | "at" | "read">) {
  const notice: Notice = { ...n, id: `n${Date.now()}${Math.random().toString(36).slice(2, 7)}`, at: Date.now(), read: false };
  notices = [notice, ...notices].slice(0, 50);
  emit("notice", notice);
}

function mapNotice(n: R.Notice): Omit<Notice, "id" | "at" | "read"> | null {
  switch (n.kind) {
    case "update-available":
      return { level: "info", title: `Release ${n.release.version} is available`, body: n.release.notes || `${n.release.files} files on ${n.release.channel}.` };
    case "update-scheduled":
      return { level: "info", title: "Update scheduled", body: `It downloads between ${hh(n.window.startHour)} and ${hh(n.window.endHour)}.` };
    case "crash":
      return { level: "error", title: "The game closed unexpectedly", body: `Exit code ${n.exit.exitCode ?? "?"} after ${n.exit.runSecs} s. Export diagnostics to keep the crash logs.` };
    case "play-failed":
      return { level: "error", title: "Could not do that", body: n.error.message };
    case "check":
      return n.result ? { level: "info", title: n.result.needsUpdate ? "Update available" : "Up to date", body: `Release ${n.result.release.version}` } : null;
    default:
      return null;
  }
}

// ------------------------------------------------------------------ boot + settings
export async function bootstrap(): Promise<Bootstrap> {
  await ensureStarted();
  const b = get(raw.bootstrapInfo);
  if (!b) throw { code: "no_tauri", message: "Open this page from the Atherion launcher (the engine runs in the app)." } as CommandError;
  const s = get(raw.settings) ?? b.settings;
  return {
    version: b.version,
    identifier: b.identifier,
    settings: toFull(s),
    settingsIssues: b.settingsIssues,
    corruptBackup: b.corruptBackup,
    configDir: b.configDir,
    logDir: b.logDir,
    feedConfigured: b.feedConfigured,
    firstRun: Object.keys(s.profiles).length === 0,
    platform: b.platform ?? "windows",
  };
}

/** Linux: the Wine runners found on this PC and the one Play would use with the stored settings. */
export async function wineStatus(): Promise<WineStatus> {
  await ensureStarted();
  return raw.app.wineStatus();
}

export async function settingsGet(): Promise<FullSettings> {
  await ensureStarted();
  return toFull(currentRaw());
}

/** Change only the given keys (dialogs, menus, toggles). Everything else stays as stored. */
export async function settingsPatch(p: Partial<FullSettings>, reason = "patch"): Promise<FullSettings> {
  await ensureStarted();
  const cur = toFull(currentRaw());
  return settingsSave({ ...cur, ...p }, cur, reason);
}

/** Saves only the keys that changed (see `changedKeys`); applies side effects (autostart, live bandwidth). */
export async function settingsSave(next: FullSettings, base?: FullSettings, reason = "settings-page"): Promise<FullSettings> {
  await ensureStarted();
  const prev = currentRaw();
  const patch = changedKeys(prev, next, base);
  if (Object.keys(patch).length === 0) return toFull(prev);
  let stored = await raw.saveSettings(patch as Partial<R.Settings>, reason);
  if ("startWithWindows" in patch || "startMinimized" in patch) {
    try {
      // HKCU Run key; the shell stores the two keys again only when the registry write worked
      await raw.app.autostartSet(stored.startWithWindows, stored.startMinimized);
    } catch (e) {
      await raw.saveSettings({ startWithWindows: prev.startWithWindows, startMinimized: prev.startMinimized }, "autostart-failed");
      throw err(e);
    }
    stored = await raw.app.settingsGet();
    raw.settings.set(stored);
  }
  if ("bandwidthLimitKbps" in patch || "bandwidthLimitWhilePlayingKbps" in patch) {
    const snap = get(raw.snapshot);
    if (snap?.op) {
      const kbps = snap.game && stored.bandwidthLimitWhilePlayingKbps > 0 ? stored.bandwidthLimitWhilePlayingKbps : stored.bandwidthLimitKbps;
      await raw.engine.setBandwidth(kbps).catch(() => {});
    }
  }
  return toFull(stored);
}

// ------------------------------------------------------------------ engine ops
export async function engineState(): Promise<EngineState> {
  await ensureStarted();
  await raw.refresh();
  return deriveState();
}

export async function engineCheck(): Promise<EngineState> {
  await ensureStarted();
  // "Check for updates" covers the launcher too (§2.11); its result arrives as a launcher-update event
  if (raw.inTauri) void launcherCheck().then((u) => emit("launcher-update", u));
  await raw.checkNow();
  return deriveState();
}

/** Start the update. A no-op when an op already runs (e.g. the install the wizard just started). */
export async function engineUpdate(): Promise<void> {
  await ensureStarted();
  await raw.refresh();
  if (get(raw.snapshot)?.op) return;
  await raw.engine.update();
  await raw.refresh();
}
/** Pre-download the channel's scheduled release (game page button; Resume after a pause). */
export async function predownloadStart(): Promise<void> {
  await ensureStarted();
  await raw.engine.predownloadStart();
  await raw.refresh();
}
export async function predownloadPause(): Promise<void> {
  await raw.engine.predownloadPause();
  await raw.refresh();
}
export async function enginePause(): Promise<void> {
  await raw.engine.pause();
  await raw.refresh();
}
export async function engineResume(): Promise<void> {
  await raw.engine.resume();
  await raw.refresh();
}
/** Repair dialog: `restoreToggles` re-enables renamed `.DISABLED` patches (default), `restoreUserEditable` also resets
 * user-editable files such as dxvk.conf. */
export async function engineRepair(opts: { restoreToggles?: boolean; restoreUserEditable?: boolean } = {}): Promise<void> {
  await raw.engine.repair(undefined, opts);
  await raw.refresh();
}

export async function engineVerify(): Promise<VerifyReport> {
  const r = await raw.engine.verify();
  return {
    ok: Math.max(0, r.files - r.missing.length - r.modified.length),
    modified: r.modified,
    missing: r.missing,
    toggles: r.kept.filter(([, why]) => /Toggle/.test(why)).map(([p]) => p),
    foreignMpqs: r.foreign.archives.map((a) => ({ path: a.path, overridesDbc: a.overridesDbc })),
  };
}

/** Launch sequence §2.6 (update first if needed, toggles, cache, realmlist, Config.wtf, spawn). */
/** `behavior`: what the launcher does once the game runs, for this launch only (default = settings.launchBehavior). */
export async function play(behavior?: FullSettings["launchBehavior"]): Promise<void> {
  await ensureStarted();
  launching = true;
  pushState();
  try {
    await raw.client.play(undefined, behavior);
  } catch (e) {
    throw err(e);
  } finally {
    launching = false;
    await raw.refresh();
    pushState();
  }
}

export async function profileSwitch(p: ProfileId): Promise<EngineState> {
  await ensureStarted();
  const snap = get(raw.snapshot);
  if (snap?.op || snap?.game) throw { code: "busy", message: "Wait until the update or the game has finished." } as CommandError;
  if (!currentRaw().profiles[p]) throw { code: "no_profile", message: `The ${p === "hd" ? "Ultra-HD" : "Standard"} profile is not set up yet (Settings → Game, or the setup wizard).` } as CommandError;
  await raw.saveSettings({ activeProfile: p }, "profile-switch");
  raw.check.set(null);
  return engineCheck();
}

/** `reason` names the control (logged by the shell next to the channel change). */
export async function channelSwitch(c: "stable" | "test", reason = "channel-switch"): Promise<EngineState> {
  await ensureStarted();
  await raw.saveSettings({ channel: c }, reason);
  raw.check.set(null);
  return engineCheck();
}

// ------------------------------------------------------------------ add-ons (components)
async function releaseComponents(): Promise<{ version: string; components: R.Component[] }> {
  const c = get(raw.check);
  if (c) return { version: c.release.version, components: c.release.components };
  const st = await raw.feed.status();
  return { version: st.release?.version ?? "", components: st.release?.components ?? [] };
}

export async function componentsGet(profile: ProfileId): Promise<Component[]> {
  await ensureStarted();
  const { version, components } = await releaseComponents();
  const on = new Set(currentRaw().profiles[profile]?.components ?? []);
  return components
    .filter((c) => !c.profiles || c.profiles.includes(profile))
    .map((c) => ({
      id: c.id,
      title: c.title,
      description: c.description ?? "",
      category: c.category ?? "Add-ons",
      dependsOn: c.dependsOn ?? [],
      profiles: c.profiles ?? ["pristine", "hd"],
      enabled: on.has(c.id),
      core: false,
      sizeBytes: 0,
      version,
    }));
}

export async function componentsSet(ids: string[]): Promise<Component[]> {
  await raw.addons.setComponents(ids);
  await raw.refresh();
  return componentsGet(currentRaw().activeProfile);
}

export async function userAddonsGet(): Promise<UserAddon[]> {
  return raw.addons.userAddons();
}
/** Every add-on folder of the active profile (.toc metadata, feed components marked) + the characters' AddOns.txt. */
export async function addonsCatalog(): Promise<AddonCatalog> {
  try {
    return await raw.addons.catalog();
  } catch (e) {
    throw err(e);
  }
}
/** Enable / disable for one character key ("ACCOUNT/Realm/Name") or null = all characters. WTF is backed up first. */
export async function addonsEnable(character: string | null, changes: { folder: string; enabled: boolean }[]): Promise<AddonEnableResult> {
  try {
    return await raw.addons.enable(character, changes);
  } catch (e) {
    throw err(e);
  }
}
/** Delete one of the player's own add-ons (Recycle Bin when possible). */
export async function addonsDelete(folder: string): Promise<AddonDeleteResult> {
  try {
    return await raw.addons.remove(folder);
  } catch (e) {
    throw err(e);
  }
}
/** Components update together with releases; there is no separate add-on catalog yet. */
export async function addonUpdatesGet(): Promise<AddonUpdateInfo[]> {
  return [];
}
export async function addonsUpdateAll(): Promise<void> {
  await engineUpdate();
}

export async function addonProfilesGet(): Promise<AddonProfile[]> {
  await ensureStarted();
  const s = currentRaw();
  const cur = JSON.stringify([...(s.profiles[s.activeProfile]?.components ?? [])].sort());
  return Object.entries(s.addonSets).map(([name, components]) => ({ id: name, name, components, active: JSON.stringify([...components].sort()) === cur }));
}
export async function addonProfileApply(id: string): Promise<AddonProfile[]> {
  await raw.addons.applySet(id);
  await raw.refresh();
  return addonProfilesGet();
}
/** Names are component-id style (lowercase letters, digits, dot, dash), the shell rejects others. */
export async function addonProfileSave(name: string, components: string[]): Promise<AddonProfile[]> {
  const id = name.trim().toLowerCase().replace(/[^a-z0-9.-]+/g, "-").replace(/^-+|-+$/g, "") || "set";
  const sets = { ...currentRaw().addonSets, [id]: components };
  await raw.saveSettings({ addonSets: sets });
  return addonProfilesGet();
}

// ------------------------------------------------------------------ folders, links, window
const FOLDER: Record<FolderKind, R.FolderKind> = { game: "profile", addons: "addons", logs: "logs", screenshots: "screenshots", config: "wtf" };
export async function openFolder(kind: FolderKind | R.FolderKind): Promise<void> {
  const k = (FOLDER as Record<string, R.FolderKind>)[kind] ?? (kind as R.FolderKind);
  await raw.app.openFolder(k);
}

/** Fixed link table in Rust. Links that are not configured yet show a notice instead. */
export async function openExternal(key: ExternalKey | string): Promise<void> {
  await ensureStarted();
  if (key === "discord" || key === "discord-invite") {
    if (get(raw.bootstrapInfo)?.links.discordInvite) return raw.app.openExternal("discord-invite");
    pushNotice({ level: "info", title: "No Discord invite configured", body: "The installer's feed.json has no discordInvite yet." });
    return;
  }
  try {
    await raw.app.openExternal(key);
  } catch {
    pushNotice({ level: "info", title: "Link not configured yet", body: `The ${key} page goes live with the website (P18). Nothing was opened.` });
  }
}

/** `close` = the close button (the shell applies closeBehavior), `hide` = to the tray, `quit` = exit for real. */
export async function windowAction(a: "minimize" | "toggleMaximize" | "close" | "hide" | "quit"): Promise<void> {
  const w = getCurrentWindow();
  if (a === "minimize") await w.minimize();
  else if (a === "toggleMaximize") await w.toggleMaximize();
  else if (a === "hide") await w.hide();
  else if (a === "quit") await raw.app.quit();
  else await w.close();
}
export async function windowIsMaximized(): Promise<boolean> {
  return raw.inTauri ? getCurrentWindow().isMaximized().catch(() => false) : false;
}

/** Native tray menu labels (refreshed from the shell after start). */
export let trayMenu: string[] = ["Play Atherion", "Profile ▸ Standard | Ultra-HD", "Pause / resume updates", "Check for updates", "Open launcher", "Quit"];

// ------------------------------------------------------------------ feed + wizard (§2.2)
/** Store the feed URL (+ device token, DPAPI) and fetch + verify the channel manifest now. */
export async function feedConnect(feedUrl: string, token?: string): Promise<FeedTest> {
  await ensureStarted();
  if (feedUrl !== currentRaw().feedUrl) {
    const s = await raw.saveSettings({ feedUrl });
    if (s.feedUrl !== feedUrl) return { ok: false, tokenStored: false, version: null, channel: s.channel, offline: false, error: { code: "invalid_input", message: "Not a valid feed address: https://…, or http:// on this PC, your LAN or Tailscale." } };
  }
  if (token && token.trim()) await raw.feed.tokenSet(token.trim());
  const st = await raw.feed.status();
  return { ok: st.ok, tokenStored: st.base.tokenStored, version: st.release?.version ?? null, channel: st.base.channel, offline: st.release?.offline ?? false, error: st.error ?? null };
}

let suggestions: WizardSuggestions | null = null;
export async function wizardSuggestions(): Promise<WizardSuggestions> {
  if (!suggestions) {
    const d = await raw.wizard.detectClients();
    suggestions = { libraryRoot: d.libraryRoot, suggested: d.suggested, clients: d.clients };
  }
  return suggestions;
}

export async function wizardDetectClients(): Promise<{ path: string; version: string; sizeBytes: number }[]> {
  const s = await wizardSuggestions();
  return s.clients.map((path) => ({ path, version: "Game client found", sizeBytes: 0 }));
}

export async function wizardProbeFolder(path: string, mode: SourceMode): Promise<FolderProbe> {
  const r = await raw.wizard.probeFolder(path, mode === "in-place" ? "in-place" : "new");
  const checks: FolderCheck[] = [
    ...r.problems.map((p) => ({ id: p.code, label: p.message, ok: false })),
    { id: "rules", label: "Allowed location (not a drive root, Windows, Program Files, your user folder, Documents, Desktop, OneDrive, a network share or a junction; ≤ 120 characters)", ok: r.problems.length === 0 },
    { id: "write", label: "Write / rename / delete probe", ok: r.writable },
    { id: "link", label: r.hardLinks ? "Hard links supported: a second profile shares unchanged files with the first" : "No hard links on this drive: each profile is a full copy", ok: true },
  ];
  if (r.baseline) checks.push({ id: "baseline", label: "This is the protected baseline snapshot: it is never managed in place", ok: mode !== "in-place" });
  const kind: FolderProbe["kind"] = r.contents === "missing" ? "empty" : r.contents;
  return { path: r.path, ok: r.ok, kind, hardLinks: r.hardLinks, freeBytes: r.freeBytes ?? 0, checks };
}

/** Review step. `target` = new profile folder, `source` = client to adopt (copied, never linked). */
export async function wizardPlan(mode: SourceMode, profiles: ProfileId[], target?: string, source?: string): Promise<InstallPlan> {
  if (!target) throw { code: "invalid_input", message: "Choose the install folder first." } as CommandError;
  const first: ProfileId = profiles.includes("pristine") ? "pristine" : "hd";
  const p = await raw.wizard.plan(target, mode, mode === "adopt" ? source : undefined, first);
  const eta = p.downloadBytes / 20e6 + p.seedBytes / 400e6; // ~20 MB/s download, ~400 MB/s local copy
  return {
    filesFromSource: p.filesFromSource,
    filesToDownload: p.filesToDownload,
    downloadBytes: p.downloadBytes,
    freeBytes: p.freeBytes,
    etaSec: Math.max(1, Math.round(eta)),
    version: p.version,
    copiesFromSource: p.copiesFromSource,
    spaceNeeded: p.spaceNeeded,
  };
}

function hdPathFor(path: string): string {
  return /\\Standard$/i.test(path) ? path.replace(/\\Standard$/i, "\\Ultra-HD") : `${path}-HD`;
}

/** Create the first profile and start its install; a second (Ultra-HD) one follows when it finishes. */
export async function profileCreate(mode: SourceMode, path: string, profiles: ProfileId[], source?: string): Promise<void> {
  await ensureStarted();
  const first: ProfileId = profiles.includes("pristine") ? "pristine" : "hd";
  pendingHd = first === "pristine" && profiles.includes("hd") ? hdPathFor(path) : null;
  await raw.wizard.createProfile(first, path, mode, mode === "adopt" ? source : undefined);
  await raw.refresh();
}

export async function profileUninstall(p: ProfileId, opts: { keepWtf: boolean; keepScreenshots: boolean; keepAddons: boolean }): Promise<void> {
  const removeUserData = !(opts.keepWtf || opts.keepScreenshots || opts.keepAddons);
  await raw.wizard.removeProfile(p, true, removeUserData);
  await raw.refresh();
}

// ------------------------------------------------------------------ versions (§3.9)
export async function releasesGet(): Promise<Release[]> {
  try {
    const list = await raw.engine.releases(10);
    return list.map((r) => ({ version: r.version, channel: r.channel, sequence: r.sequence, createdAt: r.createdAt, sizeBytes: r.bytes, notes: r.notes, rollbackOf: r.rollbackOf, installed: r.installed }));
  } catch {
    return [];
  }
}
export async function rollbackTo(version: string): Promise<void> {
  await raw.engine.rollbackTo(version);
  await raw.refresh();
}
export async function unpinVersion(): Promise<void> {
  await raw.engine.unpin();
  const s = await raw.app.settingsGet();
  raw.settings.set(s);
  await raw.checkNow();
}

/** Markdown body → plain lines (list items, paragraphs; headings dropped). */
function bodyLines(body: string): string[] {
  return (body || "")
    .split(/\r?\n/)
    .map((l) => l.replace(/^\s*(?:[-*+]|\d+\.)\s+/, "").replace(/^>\s*/, "").trim())
    .filter((l) => l && !/^#{1,6}\s/.test(l));
}

/**
 * Patch notes: the API's patch notes (`/v1/content/patch-notes`, website content build) merged with the release
 * notes of the signed feed releases, newest first. Either source may be missing (offline / no feed).
 */
export async function patchNotesGet(): Promise<PatchNote[]> {
  const [rel, api] = await Promise.all([releasesGet(), raw.account.content("patch-notes").catch(() => null)]);
  const fromFeed: PatchNote[] = rel.map((r) => ({
    version: r.version,
    date: r.createdAt.slice(0, 10),
    title: r.rollbackOf ? `Rollback to ${r.rollbackOf}` : `Release ${r.version}`,
    tags: ["Client"],
    items: (r.notes || "No notes for this release.").split(/\r?\n/).map((l) => l.replace(/^\s*[-*]\s*/, "").trim()).filter(Boolean),
  }));
  const seen = new Set(fromFeed.map((p) => p.version));
  const fromApi: PatchNote[] = (api?.items ?? [])
    .map((i) => ({
      version: i.version ?? i.date.slice(0, 10),
      date: i.date.slice(0, 10),
      title: i.title,
      tags: ["Server"] as PatchNote["tags"],
      items: bodyLines(i.body),
    }))
    .filter((p) => !seen.has(p.version));
  return [...fromFeed, ...fromApi].sort((a, b) => b.date.localeCompare(a.date));
}

// ------------------------------------------------------------------ realm (§2.4: API first, TCP probe fallback)
async function pollRealm() {
  try {
    emit("realm-status", await realmStatus());
  } catch {
    /* outside Tauri */
  }
}

function populationLabel(p: number): RealmStatus["population"] {
  // realmlist.population as the core writes it; UNVERIFIED: these bands are an approximation of the client's
  // realm-list labels (a fresh realm reports 0 = Low)
  if (p >= 2) return "Full";
  if (p >= 1) return "High";
  if (p >= 0.5) return "Medium";
  return "Low";
}

function apiHost(): string {
  try {
    return new URL(get(raw.settings)?.apiUrl || "http://127.0.0.1:8095").host;
  } catch {
    return "";
  }
}

/** `/v1/realm/status` (name, players, uptime, population); when the API is unreachable: TCP probe of 3724/8085. */
export async function realmStatus(): Promise<RealmStatus> {
  const t0 = Date.now();
  try {
    const a = await raw.account.realmStatus();
    return {
      name: a.name || REALM_NAME,
      online: a.online ? "online" : a.authOnline ? "login-only" : "offline",
      playersOnline: a.playersOnline,
      population: populationLabel(a.population),
      uptimeSec: a.uptimeSec,
      build: a.build,
      endpoint: { id: "api", host: apiHost() },
      latencyMs: Date.now() - t0,
      dbcMatch: true,
      checkedAt: Date.parse(a.checkedAt) || Date.now(),
      source: "api",
    };
  } catch {
    const r = await raw.realm.status();
    return {
      name: r.name ?? REALM_NAME,
      online: r.status,
      playersOnline: r.playersOnline ?? 0,
      population: "Low",
      uptimeSec: r.uptimeSec ?? 0,
      build: 12340,
      endpoint: { id: "probe", host: r.host },
      latencyMs: null,
      dbcMatch: true,
      checkedAt: Date.now(),
      source: r.source,
    };
  }
}
/** The API has no maintenance schedule endpoint (maintenance news items appear in the news list). */
export async function maintenanceGet(): Promise<Maintenance | null> {
  return null;
}

// ------------------------------------------------------------------ diagnostics (§2.12)
export async function diagnosticsGet(): Promise<Diagnostics> {
  await ensureStarted();
  const [sys, files, feedSt, logs, realm] = await Promise.all([
    raw.app.systemInfo(),
    raw.diagnostics.preview(),
    raw.feed.status().catch((e) => ({ ok: false, error: err(e), base: { tokenStored: false } }) as unknown as R.FeedStatus),
    raw.diagnostics.logTail(60).catch(() => [] as R.LogLine[]),
    raw.realm.status().catch(() => null),
  ]);
  const b = get(raw.bootstrapInfo);
  const st = deriveState();
  const snap = get(raw.snapshot);
  const gb = (n: number) => `${(n / 2 ** 30).toFixed(0)} GB`;
  const checks: DiagCheck[] = [
    { id: "feed", label: "Update feed", status: feedSt.ok ? "ok" : "fail", detail: feedSt.ok ? `Signature valid · release ${feedSt.release?.version} on ${feedSt.base.channel}${feedSt.release?.offline ? " (cached, feed unreachable)" : ""}` : (feedSt.error?.message ?? "not reachable") },
    { id: "token", label: "Device token", status: feedSt.base?.tokenStored ? "ok" : "warn", detail: feedSt.base?.tokenStored ? "Stored with Windows DPAPI" : "No device token stored (Setup → Update feed)" },
    { id: "profile", label: "Active profile", status: st.installedVersion ? "ok" : "warn", detail: st.installedVersion ? `${st.profile === "hd" ? "Ultra-HD" : "Standard"} · release ${st.installedVersion}` : "Not set up" },
    { id: "game", label: "Game process", status: snap?.game ? "running" : "ok", detail: snap?.game ? `running (pid ${snap.game.pid})` : snap?.lastExit ? `last exit code ${snap.lastExit.exitCode ?? "?"} after ${snap.lastExit.runSecs} s${snap.lastExit.crashed ? " (crash)" : ""}` : "not running" },
    { id: "realm", label: "Realm ports 3724 / 8085", status: realm?.status === "online" ? "ok" : realm?.status === "login-only" ? "warn" : "fail", detail: realm ? `${realm.host}: ${realm.status}` : "probe failed" },
  ];
  return {
    system: [
      { label: "Launcher", value: `${b?.version ?? "?"} (${get(raw.settings)?.channel ?? "stable"})` },
      { label: "Windows", value: `${sys.os} ${sys.osBuild}` },
      { label: "CPU", value: `${sys.cpu} · ${sys.logicalCpus} threads` },
      { label: "Memory", value: gb(sys.ramBytes) },
      { label: "GPU", value: sys.gpus.join(", ") || "unknown" },
      { label: "Config", value: b?.configDir ?? "" },
      { label: "Logs", value: b?.logDir ?? "" },
    ],
    checks,
    logTail: logs.map((l) => ({ ts: l.ts.slice(11, 19), level: (["INFO", "WARN", "ERROR", "DEBUG"].includes(l.level) ? l.level : "INFO") as "INFO", target: l.target.replace(/^bronzebeard_launcher_lib::/, ""), msg: l.msg })),
    exportContents: files.map((f) => `${f.name} (${raw.fmtBytes(f.bytes)})`),
  };
}
export async function diagnosticsExport(): Promise<string> {
  return raw.diagnostics.export();
}
export async function diagnosticsSummary(): Promise<string> {
  return raw.diagnostics.summary();
}

/** Real engine error codes (engine-ts README) with plain-language fixes. */
export const ERROR_CODES: ErrorCodeHelp[] = [
  { code: "no_feed", title: "No update feed configured", fix: "Open Setup → Update feed and enter the feed address from your installer." },
  { code: "login_required", title: "Sign-in expired or feed access revoked", fix: "Sign in again. (Owner bootstrap without an account server: paste a new device token in Setup → Update feed.)" },
  { code: "invalid_credentials", title: "Wrong account name or password", fix: "Check the account name (not the character name) and the password. After several failures you have to wait a few minutes." },
  { code: "rate_limited", title: "Too many attempts", fix: "Wait the number of seconds shown, then try again." },
  { code: "locked", title: "Account suspended or locked", fix: "The account is suspended or locked to another IP address. Contact the realm team." },
  { code: "api_unreachable", title: "Account server unreachable", fix: "Check the network (LAN / Tailscale). Update and Play keep working offline with the stored session." },
  { code: "no_api", title: "No account server configured", fix: "Set the account server address (apiUrl) in Settings, or keep playing with the device token." },
  { code: "register_on_website", title: "Create the account on the website", fix: "Registration needs a captcha and an email confirmation: use the Atherion website, then sign in here." },
  { code: "character_online", title: "The character is in the game", fix: "Log out to the login screen first, then try again." },
  { code: "character_busy", title: "Character is in a guild, group or arena team", fix: "Leave them in game first (or delete the character in game)." },
  { code: "delete_in_game", title: "Low-level character", fix: "Characters below the minimum level are erased permanently: delete them in game." },
  { code: "already_pending", title: "Service already pending", fix: "Log in with the character to complete the pending change first." },
  { code: "name_taken", title: "Name taken", fix: "Another character has this name now; ask a GM to restore it with a rename." },
  { code: "account_full", title: "Character limit reached", fix: "Delete a character first; the account already has the maximum number." },
  { code: "restore_expired", title: "Too late to restore", fix: "Deleted characters can only be restored for a limited number of days." },
  { code: "feed_unreachable", title: "Update feed unreachable", fix: "Check the network (LAN / Tailscale). You can still play the installed release offline." },
  { code: "feed_busy", title: "Update feed busy", fix: "Wait a minute and press Retry; finished downloads are kept." },
  { code: "no_release", title: "No release on this channel yet", fix: "Switch the channel (Live / PTR) or wait for the next publish." },
  { code: "bad_signature", title: "Signature check failed", fix: "Nothing was installed. The feed may be tampered with or misconfigured; tell the realm owner." },
  { code: "rollback_refused", title: "Older release refused", fix: "Anti-rollback protection: use Version history to pin an older release on purpose." },
  { code: "disk_space", title: "Not enough disk space", fix: "Free the space shown in the message, or move the profile to another drive." },
  { code: "game_running", title: "The game is running", fix: "Close the game first, then try again." },
  { code: "busy", title: "Another operation is running", fix: "Wait for the current update or repair to finish." },
  { code: "repair_needed", title: "An unfinished update is pending", fix: "Run Repair (Play ⚙ → Repair). Your settings and add-ons are kept." },
  { code: "graphics_twins", title: "Both a DLL and its .DISABLED copy exist", fix: "Run Repair, or delete one of the two files by hand." },
  { code: "launcher_update_required", title: "Launcher update required", fix: "This release needs a newer launcher. Install it, then press Play again." },
  { code: "folder_rejected", title: "Folder not allowed", fix: "Pick a folder on a local disk outside Windows, Program Files, your user folders and OneDrive." },
  { code: "offline", title: "Download needed while offline", fix: "Reconnect to the feed; the update resumes where it stopped." },
  { code: "no_game", title: "The game executable is missing", fix: "Run Repair to restore the game files." },
  { code: "no_runner", title: "No Wine runner found", fix: "Install umu-launcher (umu-run), Wine or a Steam Proton build, or set a custom command in Settings → Game → Linux." },
  { code: "bad_runner_command", title: "The custom runner command does not work", fix: "Check Settings → Game → Linux: the first word must be an installed program (a full path or a name in PATH)." },
  { code: NOT_CONNECTED, title: "Not connected yet", fix: "This feature needs a server part that is not live yet. Everything else keeps working." },
];
export async function errorHelp(code: string): Promise<ErrorCodeHelp | null> {
  return ERROR_CODES.find((e) => e.code === code) ?? null;
}
export async function errorCodesGet(): Promise<ErrorCodeHelp[]> {
  return ERROR_CODES;
}
export async function clearWdbCache(): Promise<{ freedBytes: number }> {
  const r = await raw.client.clearCache();
  return { freedBytes: r.bytes };
}

// ------------------------------------------------------------------ WTF backup / restore
/** Archives are `WTF-<profile>-<YYYYMMDDTHHMMSSZ>.zip` in %LOCALAPPDATA%\Bronzebeard\Launcher\wtf-backups. */
export async function wtfBackupsGet(): Promise<WtfBackup[]> {
  const list = await raw.client.wtfBackups();
  return list.map((b) => {
    const m = /^WTF-([a-z]+)-(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z\.zip$/.exec(b.name);
    const at = m ? Date.UTC(+m[2], +m[3] - 1, +m[4], +m[5], +m[6], +m[7]) : 0;
    const profile = (m?.[1] === "hd" ? "hd" : "pristine") as ProfileId;
    return { id: b.name, createdAt: at, sizeBytes: b.bytes, files: 0, label: b.name.replace(/\.zip$/, ""), profile };
  });
}
export async function wtfBackupCreate(_label: string): Promise<WtfBackup[]> {
  await raw.client.wtfBackup();
  return wtfBackupsGet();
}
/** The current WTF is moved aside first (nothing is lost). */
export async function wtfRestore(id: string): Promise<void> {
  // into the profile the backup was taken from (not whichever profile is active now)
  await raw.client.wtfRestore(id, wtfBackupProfile(id) ?? undefined);
}

// ------------------------------------------------------------------ launcher self-update (§2.11, P16.6)
/** Release notes of the launcher update found last (shown in the update dialog). */
export let launcherReleaseNotes = "";
function mapLauncherUpdate(u: R.LauncherUpdateInfo): LauncherUpdate {
  launcherReleaseNotes = u.notes ?? "";
  return { available: u.available, version: u.version, downloaded: u.downloaded };
}
/** The shell checks at start and every checkIntervalMinutes; this returns its last result (checks once if none). */
export async function launcherCheck(): Promise<LauncherUpdate> {
  await ensureStarted();
  if (!raw.inTauri) return { available: false, version: null, downloaded: false };
  try {
    return mapLauncherUpdate(await raw.app.launcherUpdateCheck());
  } catch {
    // feed unreachable etc.: the last known state; never block the UI start on the launcher check
    return raw.app
      .launcherUpdateStatus()
      .then(mapLauncherUpdate)
      .catch(() => ({ available: false, version: null, downloaded: false }));
  }
}
/** Install now: the launcher quits, the signed installer runs in passive mode and starts the new version. */
export async function launcherInstall(): Promise<void> {
  await ensureStarted();
  try {
    await raw.app.launcherUpdateInstall();
  } catch (e) {
    throw err(e);
  }
}

// ------------------------------------------------------------------ what's new, unread markers, play time (local)
/** What's new after a launcher self-update (once per version); null outside the launcher or when nothing is new. */
export async function whatsNewGet(): Promise<WhatsNew | null> {
  try {
    return await raw.qol.whatsNewGet();
  } catch {
    return null;
  }
}
export async function whatsNewDismiss(): Promise<void> {
  await raw.qol.whatsNewDismiss().catch(() => {});
}
/** Seen news / patch notes of the active account (outside the launcher: none, nothing unread is invented). */
export async function newsSeenGet(): Promise<NewsSeen> {
  try {
    return await raw.qol.newsSeenGet();
  } catch {
    return { ids: [], initialized: false };
  }
}
export async function newsSeenMark(ids: string[]): Promise<void> {
  if (!ids.length) return;
  await raw.qol.newsSeenMark(ids).catch(() => {});
}
/** The pending `atherion://` link (cold start or not handled yet), once; null outside the launcher. */
export async function deepLinkTake(): Promise<import("./deeplink").DeepLink | null> {
  try {
    return await raw.qol.deepLinkTake();
  } catch {
    return null;
  }
}
export async function playSessionsGet(): Promise<PlaySessions> {
  try {
    return await raw.qol.playSessions();
  } catch {
    return { totalSec: 0, count: 0, unknown: 0, recent: [] };
  }
}

// ------------------------------------------------------------------ notifications (local)
export async function noticesGet(): Promise<Notice[]> {
  await ensureStarted();
  return [...notices];
}
export async function noticesMarkRead(): Promise<void> {
  notices = notices.map((n) => ({ ...n, read: true }));
}

// ------------------------------------------------------------------ Discord (D-028a)
export async function discordGet(): Promise<DiscordInfo> {
  await ensureStarted();
  const invite = get(raw.bootstrapInfo)?.links.discordInvite ?? null;
  // counts need the invite API (P16.5); 0 = unknown
  return { inviteUrl: invite ?? "", online: 0, members: 0, name: "Atherion Community" };
}


// ================================================================== P16.5 account API (real)
// Sign-in / session / saved accounts, characters + services, stats, armory, world DB, news / dev feed, friends —
// through the shell's account commands (src-tauri/src/account.rs → bb-api-client → server/api). When the API is
// unreachable, lists come back empty (the honest pre-P16.5 behaviour) and actions reject with the API error
// (`api_unreachable`, `login_required`, …). Not available from the launcher: registration and password change
// (website flows: captcha + email verification), screenshot posting and chat (no server part).

function mapSession(s: R.Session): Session {
  return {
    account: s.account,
    expiresAt: s.expiresAt,
    feedToken: { channels: (s.feedToken.channels.length ? s.feedToken.channels : ["stable"]) as Session["feedToken"]["channels"], expiresAt: s.feedToken.expiresAt },
    deviceName: s.deviceName,
    offline: s.offline,
  };
}

/**
 * The stored session, checked with the account server (offline: the stored one with `offline: true`).
 * `null` = not signed in → the UI shows its sign-in screen (its "Play offline" button keeps the launcher usable).
 */
export async function authSession(): Promise<Session | null> {
  await ensureStarted();
  try {
    const s = await raw.account.session();
    if (s?.warning) pushNotice({ level: "warn", title: "Sign-in kept for this run only", body: s.warning });
    return s ? mapSession(s) : null;
  } catch {
    return null; // login_required (session cleared), or outside Tauri
  }
}
/**
 * Sign in. A 2FA account answers `otp_required`: without `field` = send a `second` factor; with `field`
 * ("otp" / "recoveryCode") = the sent code was wrong or already used.
 */
export async function authLogin(account: string, password: string, remember: boolean, second?: SecondFactor): Promise<Session> {
  await ensureStarted();
  try {
    const s = await raw.account.login(account, password, remember, second?.otp, second?.recoveryCode);
    if (s.warning) pushNotice({ level: "warn", title: "Sign-in kept for this run only", body: s.warning });
    return mapSession(s);
  } catch (e) {
    const x = err(e);
    if (x.code === "invalid_credentials") throw { ...x, message: "Wrong account name or password." } as CommandError;
    if (x.code === "otp_required") throw { ...x, message: x.field ? "Invalid two-factor code." : "Enter your two-factor code." } as CommandError;
    throw x;
  }
}
/** Accounts are created on the website (captcha + email verification); the launcher only signs in. */
export async function authRegister(_a: string, _e: string, _p: string, _c: string): Promise<Session> {
  throw { code: "register_on_website", message: "Create your account on the Atherion website (it sends a verification email), then sign in here." } as CommandError;
}
export async function authLogout(): Promise<void> {
  await raw.account.logout();
}
function mapSaved(list: R.SavedAccountInfo[]): SavedAccount[] {
  return list.map((a) => ({ name: a.name, lastUsed: a.lastUsed, avatar: "", active: a.active }));
}
export async function accountsSaved(): Promise<SavedAccount[]> {
  try {
    return mapSaved(await raw.account.saved());
  } catch {
    return [];
  }
}
export async function accountSwitch(name: string): Promise<Session> {
  return mapSession(await raw.account.switchTo(name));
}
export async function accountForget(name: string): Promise<SavedAccount[]> {
  return mapSaved(await raw.account.forget(name));
}
export async function accountChangePassword(_old: string, _next: string): Promise<void> {
  throw { code: "password_on_website", message: "Change your password on the Atherion website (Account → Security). Other sessions are signed out there." } as CommandError;
}

// ------------------------------------------------------------------ news, carousel, dev feed (website content)
const NEWS_ART = ["hall", "aurora", "village", "ice", "hero"];
function artFor(category: string, i: number): string {
  if (category === "release") return "forge";
  if (category === "maintenance") return "runes";
  return NEWS_ART[i % NEWS_ART.length];
}
function summaryOf(body: string): string {
  const para = (body || "").split(/\r?\n\s*\r?\n/).find((p) => p.trim() && !/^\s*#/.test(p)) ?? "";
  const plain = para.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[*_`>#]/g, "").replace(/\s+/g, " ").trim();
  return plain.length > 220 ? `${plain.slice(0, 217)}…` : plain;
}
function mapNews(items: R.NewsItem[]): NewsItem[] {
  return items.map((n, i) => ({
    id: n.id,
    date: n.date,
    category: (["release", "maintenance", "news"].includes(n.category) ? n.category : "news") as NewsItem["category"],
    title: n.title,
    summary: n.summary ?? summaryOf(n.body),
    body: n.body,
    image: artFor(n.category, i), // local art key only, never a remote URL (strict CSP)
    url: n.url && /^https:\/\//.test(n.url) ? n.url : undefined,
  }));
}
export async function newsGet(): Promise<NewsItem[]> {
  try {
    return mapNews((await raw.account.content("news")).items ?? []);
  } catch {
    return [];
  }
}
const WELCOME_SLIDE: CarouselSlide = { id: "welcome", kicker: "Atherion", title: REALM_NAME, body: "Your realm, your client, your updates. News stories appear here once the news feed is reachable.", image: "hero", cta: "", newsId: "" };
/** Up to 4 slides from the newest news items (local art keys only); the welcome slide when there is no news. */
export async function carouselGet(): Promise<CarouselSlide[]> {
  const news = await newsGet();
  if (!news.length) return [WELCOME_SLIDE];
  const kicker: Record<NewsItem["category"], string> = { release: "New release", maintenance: "Maintenance", news: "News" };
  return news.slice(0, 4).map((n) => ({ id: `slide-${n.id}`, kicker: kicker[n.category], title: n.title, body: n.summary, image: n.image, cta: "Read more", newsId: n.id }));
}
export async function devFeedGet(): Promise<DevFeedEntry[]> {
  try {
    const items = (await raw.account.content("dev-feed")).items ?? [];
    return items.map((i) => ({ id: i.id, date: i.date, title: i.title, version: i.version ?? "" }));
  } catch {
    return [];
  }
}

// ------------------------------------------------------------------ characters, services, stats
const CLASS_BY_ID: Record<number, ClassId> = { 1: "warrior", 2: "paladin", 3: "hunter", 4: "rogue", 5: "priest", 7: "shaman", 8: "mage", 9: "warlock", 11: "druid" };
const CLASS_IDS = new Set<string>(Object.values(CLASS_BY_ID));
function classOf(id: number | undefined, name: string): ClassId {
  const n = name.toLowerCase().replace(/\s+/g, "");
  // Atherion has the 9 stock classes; anything else (unexpected DBC name) shows as warrior art
  return (id !== undefined ? CLASS_BY_ID[id] : undefined) ?? (CLASS_IDS.has(n) ? (n as ClassId) : "warrior");
}
let charCache: R.Character[] = [];
function mapCharacter(c: R.Character): CharacterFull {
  return {
    guid: c.guid,
    name: c.name,
    level: c.level,
    race: c.race,
    cls: classOf(c.classId, c.class),
    faction: c.faction,
    zone: c.zone ?? "",
    guild: c.guild,
    online: c.online,
    playedSec: c.playedSec,
    gold: Math.floor(c.money / 10000),
    honorKills: c.honorKills,
    achievements: 0, // per account only (statsGet)
    honor: 0,
    arena: 0,
    lastSeen: c.lastLogout ? Date.parse(c.lastLogout) : 0,
    pendingService: (c.pendingServices[0] as CharService | undefined) ?? null,
    itemLevel: 0,
  };
}
export async function charactersGet(): Promise<CharacterFull[]> {
  try {
    charCache = await raw.account.characters();
    return charCache.map(mapCharacter);
  } catch {
    return [];
  }
}
export async function deletedCharactersGet(): Promise<DeletedCharacter[]> {
  try {
    const list = await raw.account.charactersDeleted();
    return list.map((d) => ({
      guid: d.guid,
      name: d.name,
      level: d.level,
      cls: classOf(undefined, d.class),
      race: d.race,
      deletedAt: Date.parse(d.deletedAt) || 0,
      purgeAt: d.restorableUntil ? Date.parse(d.restorableUntil) : 0,
    }));
  } catch {
    return [];
  }
}
/** Sets the `at_login` flag (the character must be offline); returns the refreshed list. */
export async function characterService(guid: number, s: CharService): Promise<CharacterFull[]> {
  await raw.account.characterService(guid, s);
  return charactersGet();
}
/** Soft delete (restorable within CharDelete.KeepDays). The UI's confirm dialog comes first; the API re-checks the name. */
export async function characterDelete(guid: number): Promise<void> {
  let c = charCache.find((x) => x.guid === guid);
  if (!c) {
    await charactersGet();
    c = charCache.find((x) => x.guid === guid);
  }
  if (!c) throw { code: "not_found", message: "That character is not on this account." } as CommandError;
  await raw.account.characterDelete(guid, c.name);
}
export async function characterRestore(guid: number): Promise<void> {
  await raw.account.characterRestore(guid);
}
/** "Unstuck": the offline character is moved to its hearthstone bind point; returns the zone name (if known). */
export async function characterUnstuck(guid: number): Promise<{ zone: string | null }> {
  try {
    const r = await raw.account.characterUnstuck(guid);
    return { zone: r.zone };
  } catch (e) {
    const ce = raw.asError(e);
    // a bb-api without the route answers 404 for a character this account does own
    if (ce.code === "not_found" && (ce.message === "No such endpoint" || charCache.some((c) => c.guid === guid)))
      throw { code: "unavailable", message: "This service isn't available on the server yet." } as CommandError;
    throw ce;
  }
}
// ------------------------------------------------------------------ bug reports (bb-api /v1/bugs)
/** Send a bug report; returns its id. Checks the form first (same limits as bb-api); `details` = the bad field. */
export async function bugReportSubmit(f: BugForm, attachDiagnostics: boolean): Promise<{ id: number }> {
  const first = Object.entries(bugFormErrors(f))[0];
  if (first) throw { code: "invalid_input", message: first[1], details: first[0] } as CommandError;
  try {
    const r = await raw.account.bugSubmit(
      {
        category: f.category,
        title: f.title.trim(),
        body: f.body.trim(),
        characterGuid: f.characterGuid ?? undefined,
        zone: f.zone?.trim() || undefined,
        clientVersion: f.clientVersion ?? undefined,
      },
      attachDiagnostics,
    );
    return { id: r.id };
  } catch (err) {
    const ce = raw.asError(err);
    // a bb-api without the route answers 404
    if (ce.code === "not_found") throw { code: "unavailable", message: "Bug reports aren't available on the server yet." } as CommandError;
    throw ce;
  }
}
/** "My reports" (newest first). An older bb-api without the route → empty list. */
export async function bugReportsMine(): Promise<BugReport[]> {
  try {
    return (await raw.account.bugsMine()).reports.map(normalizeBugReport);
  } catch (err) {
    const ce = raw.asError(err);
    if (ce.code === "not_found") return [];
    throw ce;
  }
}
function played(sec: number): string {
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  return d ? `${d} d ${h} h` : `${h} h ${Math.floor((sec % 3600) / 60)} min`;
}
export async function statsGet(): Promise<Stats> {
  try {
    const s = await raw.account.stats();
    return {
      tiles: [
        { label: "Characters", value: String(s.characters) },
        { label: `Level ${s.maxLevel}`, value: String(s.maxLevelCount), hint: "characters at the level cap" },
        { label: "Played", value: played(s.playedSec) },
        { label: "Gold", value: Math.floor(s.money / 10000).toLocaleString("en") },
        { label: "Honorable kills", value: s.honorKills.toLocaleString("en") },
        { label: "Achievements", value: String(s.achievements) },
      ],
      byClass: s.byClass.map((x) => ({ label: x.name, value: x.count })),
      byRace: s.byRace.map((x) => ({ label: x.name, value: x.count })),
      byLevelBand: s.byLevelBand.map((x) => ({ label: x.band, value: x.count })),
    };
  } catch {
    return { tiles: [], byClass: [], byRace: [], byLevelBand: [] };
  }
}

// ------------------------------------------------------------------ armory + world database (public, read-only)
const QUALITY: EquipmentSlot["quality"][] = ["poor", "common", "uncommon", "rare", "epic", "legendary", "legendary", "epic"];
const quality = (q: number | undefined): EquipmentSlot["quality"] => QUALITY[q ?? 1] ?? "common";
const LAST_SEEN_AGE: Record<R.ArmoryCharacter["lastSeen"], number | null> = { today: 0, week: 7 * 86400_000, earlier: null };
/** Character search (q ≥ 3); the first 8 hits are completed with their armory page (equipment, points). */
export async function armorySearch(q: string): Promise<ArmoryResult[]> {
  if (q.trim().length < 3) return [];
  let hits: R.ArmoryCharacterHit[];
  try {
    hits = await raw.account.armorySearchCharacters(q.trim());
  } catch {
    return [];
  }
  return Promise.all(
    hits.map(async (h, i): Promise<ArmoryResult> => {
      const base: ArmoryResult = { name: h.name, level: h.level, race: h.race, cls: classOf(undefined, h.class), guild: h.guild ?? null, zone: "", itemLevel: 0, achievementPoints: 0, lastSeen: 0, equipment: [] };
      if (i >= 8) return base;
      try {
        const c = await raw.account.armoryCharacter(h.name);
        const eq = c.equipment.map((e) => ({ slot: e.slot, item: e.name, quality: quality(e.quality), itemLevel: e.itemLevel, itemId: e.itemId, displayId: e.displayId, enchantId: e.enchantId }));
        const ilvl = eq.length ? Math.round(eq.reduce((a, e) => a + e.itemLevel, 0) / eq.length) : 0;
        const age = LAST_SEEN_AGE[c.lastSeen];
        return { ...base, guild: c.guild ?? base.guild, itemLevel: ilvl, achievementPoints: c.achievementPoints, lastSeen: age === null ? 0 : Date.now() - age, equipment: eq, appearance: c.appearance, gender: c.gender?.toLowerCase() === "female" ? "female" : "male" };
      } catch {
        return base;
      }
    }),
  );
}
function dbSubtitle(kind: DbType, h: R.DbHit): string {
  switch (kind) {
    case "item":
      return `Item level ${h.itemLevel ?? 0}${h.requiredLevel ? ` · requires level ${h.requiredLevel}` : ""}`;
    case "quest":
      return `Level ${h.level ?? "?"} quest${h.minLevel ? ` · from level ${h.minLevel}` : ""}`;
    case "npc":
      return h.subname || `Level ${h.minLevel ?? "?"}${h.maxLevel && h.maxLevel !== h.minLevel ? `–${h.maxLevel}` : ""}`;
    case "spell":
      return typeof h.rank === "string" && h.rank ? h.rank : "Spell";
    case "zone":
      return h.parent ? `Subzone of ${h.parent}` : "Zone";
  }
}
/** World DB search (q ≥ 2). "all" = items, quests and NPCs (spells / zones by their own tab; the API allows 30 searches/min). */
export async function dbSearch(q: string, type: DbType | "all"): Promise<DbResult[]> {
  const text = q.trim();
  if (text.length < 2) return [];
  const kinds: DbType[] = type === "all" ? ["item", "quest", "npc"] : [type];
  const pages = await Promise.all(kinds.map((k) => raw.account.dbSearch(k, text).catch(() => null)));
  return pages.flatMap((p, i) =>
    (p?.results ?? []).map((h) => ({
      type: kinds[i],
      id: h.id,
      name: h.name,
      subtitle: dbSubtitle(kinds[i], h),
      quality: kinds[i] === "item" ? quality(h.quality) : undefined,
      level: kinds[i] === "quest" ? h.level : kinds[i] === "npc" ? h.maxLevel : kinds[i] === "item" ? h.requiredLevel : undefined,
      displayId: kinds[i] === "item" ? h.displayId : undefined,
    })),
  );
}

import type { DbItemDetail } from "../types";
/** One item's tooltip data (world database), cached for the session; null when the API has no such item. */
const itemDetails = new Map<number, Promise<DbItemDetail | null>>();
export function dbItem(id: number): Promise<DbItemDetail | null> {
  if (!id || id < 0) return Promise.resolve(null);
  let p = itemDetails.get(id);
  if (!p) {
    p = raw.account.dbItem(id).catch(() => {
      itemDetails.delete(id);
      return null;
    });
    itemDetails.set(id, p);
  }
  return p;
}
export type { DbItemDetail } from "../types";

// ------------------------------------------------------------------ screenshots (local gallery: later), social
export async function screenshotsGet(): Promise<Screenshot[]> {
  return [];
}
export async function screenshotUpdate(_id: string, _patch: Partial<Pick<Screenshot, "tags" | "note" | "file">>): Promise<Screenshot[]> {
  return [];
}
export async function screenshotPost(_id: string, _description: string): Promise<Screenshot[]> {
  throw notConnected("social");
}
/** In-game friend lists of the account's characters with presence (online / offline), one entry per friend. */
export async function friendsGet(): Promise<Friend[]> {
  try {
    const lists = await raw.account.friends();
    const byName = new Map<string, Friend>();
    for (const l of lists) {
      for (const f of l.friends) {
        if (byName.has(f.name)) continue;
        const status = `${f.level} ${f.race} ${f.class} · friend of ${l.character}${f.note ? ` · ${f.note}` : ""}`;
        byName.set(f.name, { id: f.name, name: f.name, avatar: "", presence: f.online ? "online" : "offline", status, favorite: false, cls: f.class ? String(f.class).toLowerCase() : undefined });
      }
    }
    return [...byName.values()];
  } catch {
    return [];
  }
}
export async function chatGet(_friendId: string): Promise<ChatMessage[]> {
  return [];
}
export async function chatSend(_friendId: string, _text: string): Promise<ChatMessage[]> {
  throw notConnected("social");
}
export async function presenceSet(_p: Friend["presence"]): Promise<void> {}

// ------------------------------------------------------------------ armory 3D models (D-032, real: src-tauri/src/model.rs)
/** The 3D model service; `start` opens the player's client in the background (once, ~30 s). */
export async function modelStatus(start = false): Promise<ModelStatus> {
  if (!raw.inTauri) return { state: "unavailable", error: null, baseUrl: null };
  try {
    const s = await raw.model.status(start);
    return { state: s.state, error: s.error, baseUrl: s.baseUrl };
  } catch (e) {
    return { state: "error", error: err(e).message, baseUrl: null };
  }
}

/** Talent Builder trees of one class from the player's client (D-032); poll while `state` is "loading". */
export async function talentData(classId: number): Promise<TalentData> {
  if (!raw.inTauri) return { state: "unavailable", error: null, tree: null, baseUrl: null };
  try {
    const r = await raw.model.talents(classId);
    return { state: r.state, error: r.error, tree: r.tree, baseUrl: r.baseUrl };
  } catch (e) {
    return { state: "error", error: err(e).message, tree: null, baseUrl: null };
  }
}
export * from "./talents";

// ------------------------------------------------------------------ client art (D-032, real)
/** Status of the local client-art cache; outside the app (browser dev) the UI serves static/client-art itself. */
export async function clientArtStatus(): Promise<ClientArtInfo> {
  if (!raw.inTauri) return { ready: false, running: false, files: 0, done: 0, total: 0, error: null, source: null, baseUrl: null };
  return { ...(await raw.clientArt.status()) };
}
/** Re-extract the art from the Standard profile (background; `on("client-art")` fires when done). */
export async function clientArtExtract(): Promise<ClientArtInfo> {
  await ensureStarted();
  try {
    return { ...(await raw.clientArt.extract()) };
  } catch (e) {
    throw err(e);
  }
}

// ================================================================== P20.16 shop (real: src-tauri/src/shop.rs → bb-api /v1/shop/*)
// The API's shapes pass through unchanged (shop-types.ts). Rules the UI shows (badges, buy state, texts) are in
// shop-logic.ts, shared with ui-v3's mock. Errors keep the API's code (`insufficient_funds`, `login_required`, …);
// `shopErrorText` turns them into a sentence.
export * from "./shop-logic";
import type * as S from "./shop-types";
import * as N from "./shop-normalize";
export * from "./shop-normalize";

const shopErr = (e: unknown): CommandError => err(e);
async function shopCall<T>(f: () => Promise<T>): Promise<T> {
  await ensureStarted();
  try {
    return await f();
  } catch (e) {
    throw shopErr(e);
  }
}
export const shopConfig = () => shopCall(async () => N.normConfig(await raw.shop.config(), true));
let lastCats: S.ShopCategory[] = [];
export const shopCatalog = (q: S.ShopQuery = {}) =>
  shopCall(async () => {
    const c = N.normCatalog(await raw.shop.catalog(q));
    if (c.categories.length) lastCats = c.categories;
    return c;
  });
export const shopOffer = (sku: string) => shopCall(async () => N.normDetail(await raw.shop.offer(sku), lastCats));
export async function shopSuggest(q: string): Promise<S.ShopSuggestion[]> {
  if (q.trim().length < 2) return [];
  try {
    return ((await raw.shop.suggest(q.trim())).suggestions ?? []).map(N.normSuggestion);
  } catch {
    return [];
  }
}
export const shopPacks = () => shopCall(() => raw.shop.packs());
export const shopWallet = () => shopCall(() => raw.shop.wallet());
export const shopLedger = (page = 1) => shopCall(async () => { const l = await raw.shop.ledger(page); return { ...l, items: l.items.map(N.normLedgerRow) }; });
export const shopOrderCreate = (o: S.NewShopOrder) => shopCall(async () => N.normOrder(await raw.shop.orderCreate(o)));
export const shopOrders = (page = 1) => shopCall(async () => { const l = await raw.shop.orders(page); return { ...l, items: l.items.map(N.normOrder) }; });
export const shopOrder = (id: string) => shopCall(async () => N.normOrder(await raw.shop.order(id)));
export const shopOrderCancel = (id: string) => shopCall(async () => N.normOrder(await raw.shop.orderCancel(id)));
export const shopOrderResend = (id: string) => shopCall(async () => N.normOrder(await raw.shop.orderResend(id)));
/** "Preview in game": the worldserver shows the try-on at the character's next login (bb-api). */
export const shopPreviewInGame = (sku: string) => shopCall(() => raw.shop.preview(sku));
export const shopRefundRequest = (id: string, reason: string, lines?: number[]) => shopCall(async () => N.normOrder(await raw.shop.refundRequest(id, reason, lines)));
export const shopWishlist = () => shopCall(async () => ({ items: (await raw.shop.wishlist()).items.map(N.normWish) }));
/** Add (with sale alerts) or remove a wishlist item. */
export async function shopWishlistSet(sku: string, on: boolean, notifySale = true): Promise<void> {
  await shopCall(() => (on ? raw.shop.wishlistPut(sku, notifySale).then(() => undefined) : raw.shop.wishlistDelete(sku)));
}
export const shopNotices = () => shopCall(() => raw.shop.notices());
export const shopNoticesSeen = (ids?: string[]) =>
  shopCall(async () => {
    const r = await raw.shop.noticesSeen(ids);
    // bb-api answers 204: ask for the count again
    return r && typeof r.unseen === "number" ? r : { unseen: (await raw.shop.notices()).unseen };
  });
export async function shopNoticesPoll(): Promise<void> {
  if (raw.inTauri) await raw.shop.noticesPoll().catch(() => {});
}
export const shopCheckout = (packSku: string, idemKey: string) => shopCall(() => raw.shop.checkout(packSku, idemKey));
export const shopPayments = (page = 1) => shopCall(() => raw.shop.payments(page));
export const shopPayment = (id: string) => shopCall(() => raw.shop.payment(id));
/** Ask the shell to extract the shown offers' icons / art from the player's client (no-op outside the app). */
export async function shopArtEnsure(icons: string[], art: string[] = []): Promise<void> {
  if (!raw.inTauri || (!icons.length && !art.length)) return;
  await raw.shop.artEnsure([...new Set(icons)], [...new Set(art)]).catch(() => {});
}
