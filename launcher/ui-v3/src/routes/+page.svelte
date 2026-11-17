<script lang="ts">
  import "../app.css";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import { app, pageTitle, type Page } from "$lib/app.svelte";
  import { t, isLang } from "$lib/i18n";
  import { notConnectedText } from "$lib/i18n/engine-text";
  import * as engine from "$lib/engine";
  import TitleBar from "$lib/components/TitleBar.svelte";
  import FavBar from "$lib/components/FavBar.svelte";
  import StatusBar from "$lib/components/StatusBar.svelte";
  import SocialPanel from "$lib/components/SocialPanel.svelte";
  import WindowControls from "$lib/components/WindowControls.svelte";
  import MaintenanceBanner from "$lib/components/MaintenanceBanner.svelte";
  import Toasts from "$lib/components/Toasts.svelte";
  import Drawers from "$lib/components/Drawers.svelte";
  import Dialogs from "$lib/components/Dialogs.svelte";
  import Wizard from "$lib/components/Wizard.svelte";
  import Welcome from "$lib/components/Welcome.svelte";
  import DevPanel from "$lib/components/DevPanel.svelte";
  import Home from "$lib/pages/Home.svelte";
  import Game from "$lib/pages/Game.svelte";
  import News from "$lib/pages/News.svelte";
  import PatchNotes from "$lib/pages/PatchNotes.svelte";
  import Armory from "$lib/pages/Armory.svelte";
  import Talents from "$lib/pages/Talents.svelte";
  import Database from "$lib/pages/Database.svelte";
  import Screenshots from "$lib/pages/Screenshots.svelte";
  import Stats from "$lib/pages/Stats.svelte";
  import Account from "$lib/pages/Account.svelte";
  import Addons from "$lib/pages/Addons.svelte";
  import Settings from "$lib/pages/Settings.svelte";
  import Diagnostics from "$lib/pages/Diagnostics.svelte";
  import Bugs from "$lib/pages/Bugs.svelte";
  import Shop from "$lib/pages/Shop.svelte";
  import { shop } from "$lib/shop.svelte";
  import { startGamepad } from "$lib/gamepad";

  const pages = { home: Home, game: Game, news: News, patchnotes: PatchNotes, armory: Armory, talents: Talents, database: Database, screenshots: Screenshots, stats: Stats, account: Account, addons: Addons, settings: Settings, diagnostics: Diagnostics, bugs: Bugs, shop: Shop };

  // Deep links for review/screenshots: ?lang=&page=&scenario=&freeze=1&dialog=&wizard=&social=collapsed&panel=notifications|chat&news=<id>&hero=less
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  let main: HTMLElement | undefined = $state();

  onMount(async () => {
    const scenario = (q.get("scenario") ?? undefined) as engine.Scenario | undefined;
    if (q.get("maintenance") === "0") engine.mockControl.setMaintenance(false);
    if (q.get("shop")) engine.mockShop.setScenario(q.get("shop")!, q.get("freeze") === "1");
    // ?lang=de|fr|es|ru|en: review / screenshots in one language (overrides the stored choice for this session)
    const lang = q.get("lang");
    await app.init({ scenario, freeze: q.get("freeze") === "1", page: (q.get("page") as Page) ?? undefined, lang: isLang(lang) ? lang : undefined });
    if (q.get("news")) app.newsId = q.get("news");
    // Talent Builder review/shots: ?page=talents&talents=<build code>
    if (q.get("talents")) app.talentCode = q.get("talents");
    if (q.get("social") === "collapsed") app.socialCollapsed = true;
    if (q.get("social") === "open") app.socialCollapsed = false;
    if (q.get("panel") === "notifications") app.notificationsOpen = true;
    if (q.get("panel") === "chat") app.chatOpen = true;
    if (q.get("wizard")) app.wizardOpen = true;
    if (q.get("slide")) app.slideIndex = Number(q.get("slide"));
    if (q.get("hero") === "less") app.heroCollapsed = true;
    // shop deep links (mock review / shots): &shopview=browse|detail|wishlist|orders|points &sku= &cat= &q= &checkout=cart|gift|buy
    const sv = q.get("shopview");
    if (sv) shop.open(sv as typeof shop.view, { cat: q.get("cat") ?? undefined, q: q.get("q") ?? undefined, sale: q.get("sale") === "1" || undefined });
    if (q.get("sku")) shop.openOffer(q.get("sku")!);
    startGamepad();
    const ck = q.get("checkout");
    if (ck) {
      const sku = q.get("sku") ?? "mount-big-battle-bear";
      void engine.shopOffer(sku).then(async (d) => {
        const extra = ck === "cart" ? await engine.shopOffer("pet-baby-blizzard-bear") : null;
        if (ck === "cart") shop.cart = extra ? [d, extra] : [d];
        shop.checkout = { lines: ck === "cart" && extra ? [d, extra] : [d], gift: ck === "gift", fromCart: ck === "cart" };
      });
    }
    const dlg = q.get("dialog");
    if (dlg === "error") app.dialog = { kind: "error", error: (app.engine?.error ?? { code: "BB-LOCKED", message: "Data/patch-BB.MPQ is in use by another process.", step: "applying", details: "MoveFileExW failed 3× (os error 32). Transaction rolled back." }) };
    else if (dlg === "rollback") app.dialog = { kind: "rollback", version: "1.1.3" };
    else if (dlg === "crash") app.dialog = { kind: "crash", exitCode: 132 };
    else if (dlg) app.dialog = { kind: dlg } as typeof app.dialog;
  });

  $effect(() => {
    if (!app.settings) return;
    const root = document.documentElement;
    root.dataset.motion = app.reducedMotion ? "reduced" : "full";
    const theme = app.settings.theme === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : app.settings.theme;
    root.dataset.theme = theme;
    root.style.setProperty("--font-scale", String(app.settings.fontScale ?? 1));
    root.style.zoom = String(app.settings.uiScale ?? 1);
  });

  $effect(() => {
    void app.page;
    main?.scrollTo({ top: 0 });
  });

  // P20.16 shop: start (wallet, notices badge, new items) once signed in; again for another account
  let shopAcct = "";
  $effect(() => {
    const n = app.ready && app.session && !app.session.local ? app.session.account.name : "";
    if (n && n !== shopAcct) {
      const first = !shopAcct;
      shopAcct = n;
      void (first ? shop.start() : shop.refresh());
    }
  });
  // unread markers: the seen list of the signed-in account (again after an account switch)
  let seenAcct: string | null = null;
  $effect(() => {
    const n = app.ready && app.session ? app.session.account.name : null;
    if (n !== null && n !== seenAcct) {
      seenAcct = n;
      void app.loadSeen();
    }
  });
  // leaving the Shop after seeing its updates marks them read (Battle.net-style); visiting clears the new-items count
  let wasShop = false;
  $effect(() => {
    const now = app.page === "shop";
    if (now && !wasShop) shop.visited();
    if (!now && wasShop) void shop.markSeen();
    wasShop = now;
  });

  function keys(e: KeyboardEvent) {
    // Ctrl+1..9 page shortcuts; Alt+Left/Right history (Battle.net back/forward)
    if (e.ctrlKey && !e.shiftKey && /^[1-9]$/.test(e.key)) {
      const order: Page[] = ["home", "game", "news", "patchnotes", "armory", "database", "addons", "account", "settings"];
      app.go(order[Number(e.key) - 1]);
      e.preventDefault();
    }
    if (e.altKey && e.key === "ArrowLeft") app.back();
    if (e.altKey && e.key === "ArrowRight") app.forward();
  }
  const Current = $derived(pages[app.page]);
  // Pages whose data needs a server part that is not live yet: say so instead of showing nothing.
  const NEEDS: Partial<Record<Page, keyof engine.Connected>> = { news: "news", armory: "armory", database: "armory", stats: "armory", account: "accounts", bugs: "accounts", screenshots: "social" };
  const notConnected = $derived.by(() => {
    const k = NEEDS[app.page];
    if (!k || engine.connected[k]) return "";
    if (app.page === "screenshots") return t("shell.ncScreenshots");
    return notConnectedText(k);
  });
</script>

<svelte:window onkeydown={keys} />
<svelte:head><title>Atherion · {pageTitle(app.page)}</title></svelte:head>

<a class="skip" href="#main">{t("shell.skip")}</a>

{#if app.ready}
  {#if !app.session}
    <Welcome />
  {:else}
    <div class="shell" in:fade={{ duration: 200 }}>
      <div class="col">
        <TitleBar />
        <FavBar />
        <MaintenanceBanner />
        <main id="main" bind:this={main} tabindex="-1" aria-label={pageTitle(app.page)}>
          {#key app.page}
            <div class="pagewrap" in:fade={{ duration: app.reducedMotion ? 0 : 160 }}>
              {#if notConnected}<p class="nc" role="note"><b>{t("nc.title")}</b> {notConnected}</p>{/if}
              <Current />
            </div>
          {/key}
        </main>
        <StatusBar />
      </div>
      <SocialPanel />
    </div>
    <Drawers />
  {/if}
  <WindowControls />
  {#if app.wizardOpen}<Wizard />{/if}
  <Dialogs />
  <Toasts />
  <DevPanel />
{:else}
  <div class="boot" role="status" aria-busy="true" aria-label={t("common.loading")}>
    <div class="skel bootskel"></div>
  </div>
{/if}

<style>
  .skip { position: fixed; left: 12px; top: -60px; z-index: 200; padding: 8px 14px; border-radius: var(--r-s); background: var(--primary); color: var(--on-primary); font-weight: 700; }
  .skip:focus { top: 10px; }
  .shell { display: flex; height: 100vh; background: var(--shell-bg); }
  .col { flex: 1; min-width: 0; display: flex; flex-direction: column; padding: 0 0 0 20px; }
  main { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth; padding-right: 12px; margin-top: 14px; scrollbar-gutter: stable; }
  main:focus { outline: none; }
  .pagewrap { min-height: 100%; container-type: inline-size; container-name: page; }
  .nc { margin: 0 0 14px; padding: 10px 14px; border-radius: var(--r-s); border: 1px solid var(--line); background: var(--surface); color: var(--text-2); font-size: 0.88rem; }
  .nc b { color: var(--text); }
  .boot { position: fixed; inset: 0; display: grid; place-items: center; background: var(--bg); }
  @media (max-width: 1180px) { .col { padding-left: 14px; } main { margin-top: 12px; } }
</style>
