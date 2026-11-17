// App state (Svelte 5 runes). Subscribes to engine events once; pages read from here.
import * as engine from "./engine";
import type {
  Bootstrap,
  CarouselSlide,
  CommandError,
  DiscordInfo,
  EngineState,
  FullSettings,
  LauncherUpdate,
  Maintenance,
  NewsItem,
  Notice,
  ProfileId,
  RealmStatus,
  Session,
  WhatsNew,
} from "./engine";
import { setSoundEnabled, sfx } from "./sound";
import { distinctArt, retryArt } from "./art";
import { detectLang, isLang, setLang, t, type Lang, type TextKey } from "./i18n";

export type Page =
  | "home"
  | "game"
  | "news"
  | "patchnotes"
  | "armory"
  | "talents"
  | "database"
  | "shop"
  | "screenshots"
  | "stats"
  | "account"
  | "addons"
  | "settings"
  | "diagnostics"
  | "bugs";

const PAGE_TITLE_KEYS: Record<Page, TextKey> = {
  home: "page.home",
  game: "page.game",
  news: "page.news",
  patchnotes: "page.patchnotes",
  armory: "page.armory",
  talents: "page.talents",
  database: "page.database",
  shop: "page.shop",
  screenshots: "page.screenshots",
  stats: "page.stats",
  account: "page.account",
  addons: "page.addons",
  settings: "page.settings",
  diagnostics: "page.diagnostics",
  bugs: "page.bugs",
};
/** Page title in the chosen language (window title, main landmark, menus). */
export function pageTitle(p: Page): string {
  return t(PAGE_TITLE_KEYS[p]);
}

/** Backdrop art per page (keys map to client-art names, see art.ts; client-origin, D-032). */
export const PAGE_ART: Record<Page, string> = {
  home: "realm-bronzebeard",
  game: "realm-bronzebeard",
  news: "ls-eastern-kingdoms",
  patchnotes: "ls-blackrock-depths",
  armory: "ls-blackrock-spire",
  talents: "ls-molten-core",
  database: "ls-uldaman",
  shop: "ls-blackwing-lair",
  screenshots: "ls-zulgurub",
  stats: "ls-deeprun-tram",
  account: "realm-bronzebeard",
  addons: "ls-gnomeregan",
  settings: "ls-snowgrave",
  diagnostics: "ls-molten-core",
  bugs: "ls-molten-core",
};

/** Pages that belong to the game (the current-game tab stays active on them, as in Battle.net). */
export const GAME_PAGES: Page[] = ["game", "patchnotes", "addons", "screenshots", "stats", "account", "diagnostics", "bugs"];

export type DialogKind =
  | { kind: "error"; error: CommandError }
  | { kind: "repair" }
  | { kind: "launch-prompt" }
  | { kind: "close-prompt" }
  | { kind: "launcher-update" }
  | { kind: "whats-new" }
  | { kind: "rollback"; version: string }
  | { kind: "crash"; exitCode: number }
  | { kind: "uninstall" };

export interface Toast {
  id: number;
  level: "info" | "success" | "warn" | "error";
  text: string;
}

class App {
  ready = $state(false);
  boot = $state<Bootstrap | null>(null);
  settings = $state<FullSettings | null>(null);
  engine = $state<EngineState | null>(null);
  realm = $state<RealmStatus | null>(null);
  session = $state<Session | null>(null);
  notices = $state<Notice[]>([]);
  maintenance = $state<Maintenance | null>(null);
  launcherUpdate = $state<LauncherUpdate | null>(null);
  /** local client-art cache (D-032; null outside the app) */
  clientArt = $state<engine.ClientArtInfo | null>(null);
  discord = $state<DiscordInfo | null>(null);
  news = $state<NewsItem[] | null>(null);
  slides = $state<CarouselSlide[]>([]);
  /** What's new after a launcher self-update (shown once per version, shell qol.rs). */
  whatsNew = $state<WhatsNew | null>(null);
  /** Seen news (`news:<id>`) / patch notes (`pn:<version>`) of the active account; markers hidden until loaded. */
  seen = $state<Set<string>>(new Set());
  seenLoaded = $state(false);
  private markedSinceLoad = new Set<string>();

  page = $state<Page>("home");
  newsId = $state<string | null>(null);
  dialog = $state<DialogKind | null>(null);
  toasts = $state<Toast[]>([]);
  /** null = automatic (open on Home when wide enough, collapsed elsewhere); boolean = user choice. */
  socialPref = $state<boolean | null>(null);
  viewportW = $state(typeof window !== "undefined" ? window.innerWidth : 1280);
  notificationsOpen = $state(false);
  chatOpen = $state(false);
  wizardOpen = $state(false);
  slideIndex = $state(0);
  now = $state(Date.now());
  systemReducedMotion = $state(false);
  freeze = $state(false);
  /** Back / forward history for the title-bar arrows. */
  history = $state<Page[]>([]);
  future = $state<Page[]>([]);
  /** Game page hero: expanded (key art) or "View less". */
  heroCollapsed = $state(false);
  /** The window is maximized (the maximize button shows the restore glyph). */
  maximized = $state(false);
  /** Character name an `atherion://armory/<name>` link asked for; the Armory page searches + selects it, then clears it. */
  armoryQuery = $state<string | null>(null);
  /** Build code an `atherion://talents/<code>` link (or ?talents= in the mock) asked for; the Talents page loads it, then clears it. */
  talentCode = $state<string | null>(null);

  get socialCollapsed(): boolean {
    if (this.socialPref !== null) return this.socialPref;
    return this.viewportW < 1200;
  }
  set socialCollapsed(v: boolean) {
    this.socialPref = v;
  }

  get reducedMotion(): boolean {
    const pref = this.settings?.reducedMotion ?? "system";
    return pref === "on" || (pref === "system" && this.systemReducedMotion);
  }
  get unread(): number {
    return this.notices.filter((n) => !n.read).length;
  }
  /** Unread news articles (NEWS tab badge). */
  get newsUnread(): number {
    return this.seenLoaded && this.news ? engine.unreadNewsCount(this.news, this.seen, this.now) : 0;
  }
  /** Unread marker of one item (`engine.newsSeenId` / `engine.patchSeenId`). */
  isNew(seenId: string, date: string): boolean {
    return this.seenLoaded && engine.isUnread(seenId, date, this.seen, this.now);
  }
  get backdrop(): string {
    if (this.page === "home" && this.slides.length) return this.slides[this.slideIndex % this.slides.length].image;
    return PAGE_ART[this.page];
  }

  async init(opts: { scenario?: engine.Scenario; freeze?: boolean; page?: Page; lang?: Lang } = {}) {
    if (typeof window !== "undefined") {
      const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
      this.systemReducedMotion = mq.matches;
      mq.addEventListener("change", (e) => (this.systemReducedMotion = e.matches));
      window.addEventListener("resize", () => (this.viewportW = window.innerWidth));
    }
    engine.on("engine-state", (s) => (this.engine = s));
    engine.on("engine-progress", (p) => {
      if (this.engine) this.engine = { ...this.engine, progress: p };
    });
    engine.on("realm-status", (r) => (this.realm = r));
    engine.on("notice", (n) => {
      this.notices = [n, ...this.notices];
      this.toast(n.level, n.title);
    });
    engine.on("client-art", (s) => {
      this.clientArt = s;
      if (s.ready) retryArt();
    });
    void engine.clientArtStatus().then((s) => (this.clientArt = s.baseUrl ? s : null));
    // any stored-settings change (other dialogs, tray, shell) keeps this copy current (P16.6 channel bug)
    engine.on("settings-changed", (s) => {
      if (!this.settings) return;
      this.settings = s;
      if (!this.langOverride) this.applyLanguage();
    });
    engine.on("launcher-update", (u) => (this.launcherUpdate = u));
    // Alt+F4 / taskbar close while closeBehavior = "ask": the shell kept the window open and asks us
    engine.on("close-requested", () => (this.dialog = { kind: "close-prompt" }));
    engine.on("window-maximized", (m) => (this.maximized = m));
    // a link reaching the running window: navigate, then clear the shell's pending copy (it is for cold starts)
    engine.on("deep-link", (l) => {
      void engine.deepLinkTake();
      if (this.ready) this.openDeepLink(l);
    });
    void engine.windowIsMaximized().then((m) => (this.maximized = m));
    engine.on("game-state", (g) => {
      if (!g.running && g.exitCode && g.exitCode !== 0) this.dialog = { kind: "crash", exitCode: g.exitCode };
    });

    this.freeze = !!opts.freeze;
    const [boot, session, realm, notices, maint, lu, slides, discord] = await Promise.all([
      engine.bootstrap(),
      engine.authSession(),
      engine.realmStatus(),
      engine.noticesGet(),
      engine.maintenanceGet(),
      engine.launcherCheck(),
      engine.carouselGet(),
      engine.discordGet(),
    ]);
    this.boot = boot;
    this.settings = boot.settings as FullSettings;
    this.langOverride = !!opts.lang;
    if (opts.lang) setLang(opts.lang);
    else this.applyLanguage();
    this.session = session;
    this.realm = realm;
    this.notices = notices;
    this.maintenance = maint;
    this.launcherUpdate = lu;
    this.slides = slides;
    this.discord = discord.inviteUrl ? discord : null;
    this.engine = await engine.engineState();
    setSoundEnabled(this.settings.sound);
    this.page = opts.page ?? this.settings.startPage;
    // started from an `atherion://` link (or one arrived while loading): it wins over the start page
    const link = await engine.deepLinkTake();
    if (link) this.openDeepLink(link);
    if (opts.scenario) {
      engine.mockControl.setScenario(opts.scenario, opts.freeze);
      if (opts.scenario === "signed-out") this.session = null;
    }
    void engine.newsGet().then((n) => (this.news = distinctArt(n)));
    // first start after a self-update: the notes of that update, once (a fresh install shows nothing)
    void engine.whatsNewGet().then((w) => {
      if (!w) return;
      this.whatsNew = w;
      if (!this.dialog) this.dialog = { kind: "whats-new" };
    });
    if (!opts.freeze) {
      setInterval(() => (this.now = Date.now()), 1000);
    }
    this.ready = true;
  }

  go(page: Page, newsId: string | null = null, fromHistory = false) {
    if (page === this.page && newsId === this.newsId) return;
    if (!fromHistory) {
      this.history = [...this.history.slice(-30), this.page];
      this.future = [];
    }
    this.page = page;
    this.newsId = newsId;
    this.notificationsOpen = false;
    sfx("click", 0.18);
  }

  /** Navigate for a validated `atherion://` link (the shell already checked it; see engine-ts facade/deeplink.ts). */
  openDeepLink(l: engine.DeepLink) {
    switch (l.kind) {
      case "armory":
        this.armoryQuery = l.name;
        this.go("armory");
        break;
      case "shop":
        this.go("shop");
        void import("./shop.svelte").then(({ shop }) => shop.openOffer(l.sku));
        break;
      case "news":
        this.go("news", l.id);
        break;
      case "play":
        this.go("game");
        break;
      case "talents":
        this.talentCode = l.code;
        this.go("talents");
        break;
    }
  }

  back() {
    const prev = this.history.at(-1);
    if (!prev) return;
    this.history = this.history.slice(0, -1);
    this.future = [this.page, ...this.future];
    this.go(prev, null, true);
  }
  forward() {
    const next = this.future[0];
    if (!next) return;
    this.future = this.future.slice(1);
    this.history = [...this.history, this.page];
    this.go(next, null, true);
  }

  toast(level: Toast["level"], text: string) {
    const id = Date.now() + Math.random();
    this.toasts = [...this.toasts, { id, level, text }];
    if (level === "error") sfx("error", 0.25);
    setTimeout(() => (this.toasts = this.toasts.filter((t) => t.id !== id)), 4200);
  }

  /** ?lang= (mock review) fixes the language for this session. */
  private langOverride = false;
  /** The stored choice once the user picked one; before that the OS/browser language when supported, else English. */
  applyLanguage() {
    const s = this.settings;
    setLang(s?.languageSelected && isLang(s.language) ? s.language : detectLang());
  }
  /** Settings → Language: applies at once and is stored right away (no Save needed). */
  async setLanguage(l: Lang) {
    this.langOverride = false;
    setLang(l);
    await this.patchSettings({ language: l, languageSelected: true });
  }

  /** `base` = the settings the editor started from: only keys changed since then are written (P16.6). */
  async saveSettings(next: FullSettings, base?: FullSettings) {
    this.settings = await engine.settingsSave(next, base);
    setSoundEnabled(this.settings.sound);
    this.toast("success", t("settings.saved"));
  }

  async patchSettings(patch: Partial<FullSettings>) {
    if (!this.settings) return;
    this.settings = await engine.settingsPatch(patch);
  }

  /** The primary Play/Update button (LAUNCHER.md §2.6). */
  async primary() {
    const e = this.engine;
    if (!e || !this.settings) return;
    try {
      switch (e.play) {
        case "NoProfile":
          this.wizardOpen = true;
          break;
        case "UpdateAvailable":
          sfx("confirm", 0.25);
          await engine.engineUpdate();
          break;
        case "Updating":
          await engine.enginePause();
          break;
        case "Paused":
          await engine.engineResume();
          break;
        case "Ready":
          if (!this.settings.launchBehaviorAsked) {
            this.dialog = { kind: "launch-prompt" };
            return;
          }
          sfx("confirm", 0.3);
          await engine.play();
          break;
        case "Error":
          await engine.engineCheck();
          break;
        case "Blocked":
          if (e.blocked === "login") this.session = null;
          else if (e.blocked === "launcher-update") this.dialog = { kind: "launcher-update" };
          else await engine.engineCheck();
          break;
        default:
          break;
      }
    } catch (err) {
      this.dialog = { kind: "error", error: err as CommandError };
    }
  }

  async launchAfterPrompt(behavior: FullSettings["launchBehavior"], remember: boolean) {
    this.dialog = null;
    if (remember) await this.patchSettings({ launchBehavior: behavior, launchBehaviorAsked: true });
    sfx("confirm", 0.3);
    try {
      // not remembered: the choice applies to this launch only (the prompt asks again next time)
      await engine.play(remember ? undefined : behavior);
    } catch (err) {
      this.dialog = { kind: "error", error: err as CommandError };
    }
  }

  /** Run a button's engine call; a failure opens the error dialog instead of vanishing as an unhandled rejection. */
  async attempt<T>(f: () => Promise<T>): Promise<T | undefined> {
    try {
      return await f();
    } catch (err) {
      this.dialog = { kind: "error", error: err as CommandError };
      return undefined;
    }
  }

  async switchProfile(p: ProfileId) {
    try {
      await engine.profileSwitch(p);
      if (this.settings) this.settings = { ...this.settings, activeProfile: p };
    } catch (err) {
      this.toast("warn", (err as CommandError).message);
    }
  }

  async switchChannel(c: "stable" | "test", reason?: string) {
    try {
      await engine.channelSwitch(c, reason);
      if (this.settings) this.settings = { ...this.settings, channel: c };
    } catch (err) {
      this.toast("warn", (err as CommandError).message);
    }
  }

  async dismissWhatsNew() {
    this.dialog = null;
    this.whatsNew = null;
    await engine.whatsNewDismiss();
  }

  /** (Re)load the seen ids, e.g. for another account; marks made while loading are kept. */
  async loadSeen() {
    const marked = (this.markedSinceLoad = new Set());
    const r = await engine.newsSeenGet();
    this.seen = new Set([...r.ids, ...marked]);
    this.seenLoaded = true;
  }

  /** Mark news / patch notes read (opened on screen). */
  markSeen(ids: string[]) {
    const fresh = engine.newlySeen(ids, this.seen);
    if (!fresh.length) return;
    fresh.forEach((i) => this.markedSinceLoad.add(i));
    this.seen = new Set([...this.seen, ...fresh]);
    void engine.newsSeenMark(fresh);
  }

  async markNoticesRead() {
    await engine.noticesMarkRead();
    this.notices = this.notices.map((n) => ({ ...n, read: true }));
  }
}

export const app = new App();

/** Percent shown to the user: download bytes while downloading, 100 once verifying/applying. */
export function progressPct(p: import("./engine").Progress | null | undefined): number {
  if (!p) return 0;
  if (p.phase === "checking") return p.filesTotal ? Math.round((p.filesDone / p.filesTotal) * 100) : 0;
  if (p.phase === "downloading" || p.phase === "repairing") return p.bytesTotal ? Math.floor((p.bytesDone / p.bytesTotal) * 100) : 0;
  return 100;
}
