<script lang="ts">
  import "../app.css";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import { app, PAGE_TITLES, type Page } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import Backdrop from "$lib/components/Backdrop.svelte";
  import TitleBar from "$lib/components/TitleBar.svelte";
  import GameRail from "$lib/components/GameRail.svelte";
  import SocialPanel from "$lib/components/SocialPanel.svelte";
  import StatusFooter from "$lib/components/StatusFooter.svelte";
  import MaintenanceBanner from "$lib/components/MaintenanceBanner.svelte";
  import Toasts from "$lib/components/Toasts.svelte";
  import Drawers from "$lib/components/Drawers.svelte";
  import Dialogs from "$lib/components/Dialogs.svelte";
  import Wizard from "$lib/components/Wizard.svelte";
  import Welcome from "$lib/components/Welcome.svelte";
  import DevPanel from "$lib/components/DevPanel.svelte";
  import Home from "$lib/pages/Home.svelte";
  import News from "$lib/pages/News.svelte";
  import PatchNotes from "$lib/pages/PatchNotes.svelte";
  import Armory from "$lib/pages/Armory.svelte";
  import Database from "$lib/pages/Database.svelte";
  import Screenshots from "$lib/pages/Screenshots.svelte";
  import Stats from "$lib/pages/Stats.svelte";
  import Account from "$lib/pages/Account.svelte";
  import Addons from "$lib/pages/Addons.svelte";
  import Settings from "$lib/pages/Settings.svelte";
  import Diagnostics from "$lib/pages/Diagnostics.svelte";

  const pages = { home: Home, news: News, patchnotes: PatchNotes, armory: Armory, database: Database, screenshots: Screenshots, stats: Stats, account: Account, addons: Addons, settings: Settings, diagnostics: Diagnostics };

  // Deep links for review/screenshots: ?page=&scenario=&freeze=1&dialog=&wizard=&social=collapsed&panel=notifications|chat&news=<id>
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  let main: HTMLElement | undefined = $state();

  onMount(async () => {
    const scenario = (q.get("scenario") ?? undefined) as engine.Scenario | undefined;
    if (q.get("maintenance") === "0") engine.mockControl.setMaintenance(false);
    await app.init({ scenario, freeze: q.get("freeze") === "1", page: (q.get("page") as Page) ?? undefined });
    if (q.get("news")) app.newsId = q.get("news");
    if (q.get("social") === "collapsed") app.socialCollapsed = true;
    if (q.get("social") === "open") app.socialCollapsed = false;
    if (q.get("panel") === "notifications") app.notificationsOpen = true;
    if (q.get("panel") === "chat") app.chatOpen = true;
    if (q.get("wizard")) app.wizardOpen = true;
    if (q.get("slide")) app.slideIndex = Number(q.get("slide"));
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
    // new page: scroll to top and move focus to the page heading region for screen readers
    void app.page;
    main?.scrollTo({ top: 0 });
  });

  function keys(e: KeyboardEvent) {
    // Ctrl+1..9 page shortcuts; Ctrl+Shift+D toggles the mock state panel
    if (e.ctrlKey && !e.shiftKey && /^[1-9]$/.test(e.key)) {
      const order: Page[] = ["home", "news", "patchnotes", "armory", "database", "addons", "account", "settings", "diagnostics"];
      app.go(order[Number(e.key) - 1]);
      e.preventDefault();
    }
  }
  const Current = $derived(pages[app.page]);
  // Pages whose data needs a server part that is not live yet: say so instead of showing nothing.
  const NEEDS: Partial<Record<Page, keyof engine.Connected>> = { news: "news", armory: "armory", database: "armory", stats: "armory", account: "accounts", screenshots: "social" };
  const notConnected = $derived.by(() => {
    const k = NEEDS[app.page];
    if (!k || engine.connected[k]) return "";
    if (app.page === "screenshots") return "The screenshot gallery (tags, notes, posting) arrives with the community service (P16.5). “Open folder” works now.";
    return engine.NOT_CONNECTED_TEXT[k];
  });
</script>

<svelte:window onkeydown={keys} />
<svelte:head><title>Bronzebeard · {PAGE_TITLES[app.page]}</title></svelte:head>

<a class="skip" href="#main">Skip to content</a>

<Backdrop art={app.session ? app.backdrop : "peaks-dusk"} reduced={app.reducedMotion} video={app.ready && (app.page === "home" || !app.session)} frozen={app.freeze} />

{#if app.ready}
  {#if !app.session}
    <Welcome />
  {:else}
    <div class="shell" in:fade={{ duration: 400 }}>
      <TitleBar />
      <MaintenanceBanner />
      <div class="body">
        <GameRail />
        <main id="main" bind:this={main} tabindex="-1" aria-label={PAGE_TITLES[app.page]}>
          {#key app.page}
            <div class="pagewrap" in:fade={{ duration: app.reducedMotion ? 100 : 320, delay: app.reducedMotion ? 0 : 60 }}>
              {#if notConnected}<p class="nc" role="note"><b>Not connected yet.</b> {notConnected}</p>{/if}
              <Current />
            </div>
          {/key}
        </main>
        <SocialPanel />
      </div>
      <StatusFooter />
    </div>
    <Drawers />
  {/if}
  {#if app.wizardOpen}<Wizard />{/if}
  <Dialogs />
  <Toasts />
  <DevPanel />
{:else}
  <div class="boot" aria-busy="true" aria-label="Loading">
    <div class="skel bootskel"></div>
  </div>
{/if}

<style>
  .skip { position: fixed; left: 12px; top: -60px; z-index: 200; padding: 8px 14px; border-radius: 6px; background: var(--gold-200); color: #1d0f03; font-weight: 700; }
  .skip:focus { top: 10px; }
  .shell { position: relative; z-index: 1; display: flex; flex-direction: column; height: 100vh; }
  .body { flex: 1; display: flex; min-height: 0; }
  main { flex: 1; min-width: 0; overflow-y: auto; overflow-x: hidden; scroll-behavior: smooth; }
  main:focus { outline: none; }
  .pagewrap { min-height: 100%; container-type: inline-size; container-name: page; }
  .nc { margin: 16px 24px 0; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--line-strong); background: rgba(0, 0, 0, 0.55); color: var(--text-2); font-size: 0.86rem; }
  .nc b { color: var(--gold-100); }
  .boot { position: fixed; inset: 0; display: grid; place-items: center; z-index: 1; }
</style>
