<script lang="ts">
  import { tick } from "svelte";
  import { notConnectedText } from "$lib/i18n/engine-text";
  import { i18n, LANGS, LANG_NAMES, t, tn } from "$lib/i18n";
  // Header (Conquest-style layout, owner 2026-11-17): a utility row (realm menu + back/forward left; balance, download,
  // bell right) over the main nav, whose tabs split around the centred Atherion emblem.
  import { app, GAME_PAGES, progressPct, type Page } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";
  import Popover from "./Popover.svelte";
  import BalanceWidget from "./shop/BalanceWidget.svelte";
  import { shop } from "$lib/shop.svelte";

  const e = $derived(app.engine);
  const active = $derived<Page>(GAME_PAGES.includes(app.page) ? "game" : app.page);
  const tabs = $derived<{ id: Page; label: string }[]>([
    { id: "home", label: t("nav.home") },
    { id: "news", label: t("nav.news") },
    { id: "armory", label: t("nav.armory") },
    { id: "talents", label: t("nav.talents") },
    { id: "shop", label: t("nav.shop") },
    { id: "database", label: t("nav.database") },
    { id: "game", label: `Atherion${e?.channel === "test" ? ": PTR" : ""}` },
  ]);
  const half = $derived(Math.ceil(tabs.length / 2) - 1);
  const leftTabs = $derived(tabs.slice(0, half + 1));
  const rightTabs = $derived(tabs.slice(half + 1));
  const downloading = $derived(e?.play === "Updating" || e?.play === "Paused");
  const pct = $derived(progressPct(e?.progress));
  // Shop tab badge: unseen notices (deliveries, gifts, refunds, wishlist sales) + items new since the last visit (P20.16)
  const badge = $derived(shop.signedIn ? engine.shopBadge(shop.badge) : "");
  const badgeSr = $derived(
    [shop.unseen ? tn("nav.shopUpdates", shop.unseen) : "", shop.newCount ? tn("nav.shopNewItems", shop.newCount) : ""].filter(Boolean).join(", "),
  );

  // NEWS tab badge: unread articles of the signed-in account
  const newsBadge = $derived(engine.shopBadge(app.newsUnread));

  async function check(close: () => void) {
    close();
    await engine.engineCheck();
    app.toast("info", t("menu.checking"));
  }

  // Tabs keep whole words: when a label is clipped (long translations, narrow windows) the bar steps down to a
  // tighter size (fit-1, fit-2); the ellipsis is only the last resort.
  let fit = $state(0);
  function fitTabs(nav: HTMLElement) {
    const clipped = () => [...nav.querySelectorAll<HTMLElement>(".tab")].some((b) => b.scrollWidth > b.clientWidth + 1);
    let run = 0;
    const measure = async () => {
      const me = ++run;
      fit = 0;
      await tick();
      if (me !== run || !clipped()) return;
      fit = 1;
      await tick();
      if (me !== run || !clipped()) return;
      fit = 2;
    };
    const ro = new ResizeObserver(measure);
    ro.observe(nav.parentElement ?? nav);
    const mo = new MutationObserver(measure);
    mo.observe(nav, { childList: true, subtree: true, characterData: true });
    // the web font changes the label widths without any DOM change: measure again once it has loaded
    document.fonts?.ready.then(() => measure());
    document.fonts?.addEventListener("loadingdone", measure);
    measure();
    // safety net for layout changes nothing above reports (late styles, scrollbars): step down while a label is clipped
    const timer = setInterval(() => {
      if (fit < 2 && clipped()) fit += 1;
    }, 1200);
    return { destroy() { ro.disconnect(); mo.disconnect(); clearInterval(timer); document.fonts?.removeEventListener("loadingdone", measure); } };
  }
</script>

<header class="hdr">
<div class="bar" data-tauri-drag-region>
  <Popover label={`Atherion Warcraft Reborn, ${t("menu.label")}`} width={248} align="left" buttonClass="brand">
    {#snippet trigger()}
      <Logo variant="glyph" size={28} />
      <span class="realm">Atherion <span class="realm-sub">Warcraft Reborn</span></span>
      <Icon name="chevDown" size={14} stroke={2.2} />
    {/snippet}
    {#snippet children(close)}
      <button class="mi" onclick={() => { close(); app.go("settings"); }}><Icon name="gear" size={16} /><span class="grow">{t("page.settings")}</span></button>
      <button class="mi" onclick={() => { close(); app.go("diagnostics"); }}><Icon name="wrench" size={16} /><span class="grow">{t("menu.tools")}</span></button>
      <button class="mi" onclick={() => check(close)}><Icon name="refresh" size={16} /><span class="grow">{t("menu.checkUpdates")}</span></button>
      {#if !engine.connected.launcherUpdate}
        <div class="mi dim" role="note" title={notConnectedText("launcherUpdate")}><Icon name="download" size={16} /><span class="grow">{t("menu.launcherUpdatesNc")}</span></div>
      {:else if app.launcherUpdate?.available}
        <button class="mi" onclick={() => { close(); app.dialog = { kind: "launcher-update" }; }}><Icon name="download" size={16} /><span class="grow">{t("launcher.ready", { v: app.launcherUpdate.version ?? "" })}</span><span class="new">{t("common.new")}</span></button>
      {/if}
      <div class="mi-sep"></div>
      <div class="mi-head">{t("settings.language")}</div>
      {#each LANGS as l}
        <button class="mi" role="menuitemradio" aria-checked={i18n.lang === l} lang={l} onclick={() => { close(); if (i18n.lang !== l) void app.setLanguage(l); }}><Icon name="globe" size={16} /><span class="grow">{LANG_NAMES[l]}</span>{#if i18n.lang === l}<Icon name="check" size={16} />{/if}</button>
      {/each}
      <div class="mi-sep"></div>
      <button class="mi" onclick={() => { close(); engine.openExternal("support"); }}><Icon name="external" size={16} /><span class="grow">{t("menu.support")}</span></button>
      <button class="mi" onclick={() => { close(); app.go("bugs"); }}><Icon name="bug" size={16} /><span class="grow">{t("page.bugs")}</span></button>
      <button class="mi" onclick={async () => { close(); await engine.authLogout(); app.session = null; }}><Icon name="logout" size={16} /><span class="grow">{t("menu.logout")}</span></button>
      <button class="mi" onclick={() => { close(); void app.attempt(() => engine.windowAction("quit")); }}><Icon name="power" size={16} /><span class="grow">{t("menu.exit")}</span></button>
      <div class="ver num">{t("common.launcherVersion", { v: app.boot?.version ?? "0.3.0" })}</div>
      <div class="ver credit">{t("menu.iconCredit")}</div>
    {/snippet}
  </Popover>

  <div class="hist">
    <button class="sq" aria-label={t("nav.back")} title={t("nav.backTip")} disabled={!app.history.length} onclick={() => app.back()}><Icon name="arrowLeft" size={15} /></button>
    <button class="sq" aria-label={t("nav.forward")} title={t("nav.forwardTip")} disabled={!app.future.length} onclick={() => app.forward()}><Icon name="arrowRight" size={15} /></button>
  </div>


  <div class="spacer" data-tauri-drag-region></div>

  <BalanceWidget />
  {#if downloading}
    <button class="dl" onclick={() => app.go("game")} aria-label={t(e?.play === "Paused" ? "nav.dlPaused" : "nav.dlDownloading", { pct })}>
      <span class="dl-bar"><span class="dl-fill" style:width={`${pct}%`}></span></span>
      <span class="num">{e?.play === "Paused" ? t("play.paused") : `${pct}%`}</span>
    </button>
  {/if}
  <button
    class="icon-btn bell"
    aria-label={app.unread ? `${t("notif.title")}, ${tn("common.unread", app.unread)}` : t("notif.title")}
    title={t("notif.title")}
    aria-expanded={app.notificationsOpen}
    onclick={() => (app.notificationsOpen = !app.notificationsOpen)}
  >
    <Icon name="bell" size={20} />
    {#if app.unread}<span class="badge-dot">{app.unread}</span>{/if}
  </button>
</div>
<nav class="tabs fit-{fit}" aria-label={t("nav.main")} use:fitTabs>
  {#snippet tab(tb: { id: Page; label: string })}<button class="tab" class:active={active === tb.id} aria-current={active === tb.id ? "page" : undefined} onclick={() => app.go(tb.id)}>{tb.label}{#if tb.id === "shop" && badge}<span class="tab-badge" data-testid="shop-badge"><span aria-hidden="true">{badge}</span><span class="sr-only">, {badgeSr}</span></span>{/if}{#if tb.id === "news" && newsBadge}<span class="tab-badge" data-testid="news-badge"><span aria-hidden="true">{newsBadge}</span><span class="sr-only">, {tn("common.unread", app.newsUnread)}</span></span>{/if}</button>{/snippet}
  <div class="grp left">{#each leftTabs as tb}{@render tab(tb)}{/each}</div>
  <button class="emblem" aria-label={`Atherion · ${t("nav.home")}`} onclick={() => app.go("home")}><img src="/brand/atherion-emblem-480.webp" alt="" /></button>
  <div class="grp right">{#each rightTabs as tb}{@render tab(tb)}{/each}</div>
</nav>
</header>

<style>
  .hdr { flex: none; padding-right: 12px; }
  .bar { display: flex; align-items: center; gap: 12px; height: 46px; margin-top: 6px; border-bottom: 1px solid var(--line); }
  :global(.brand) {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 38px;
    padding: 0 8px 0 4px;
    margin-left: -4px;
    border: 0;
    border-radius: var(--r-xs);
    background: none;
    color: var(--text-2);
  }
  :global(.brand:hover) { color: var(--text); background: rgba(255, 220, 170, 0.05); }
  :global(.brand[aria-expanded="true"]) { color: var(--text); background: rgba(255, 220, 170, 0.08); }
  .realm { font-family: var(--f-head); font-weight: 700; font-size: 0.86rem; color: var(--text); letter-spacing: 0.02em; white-space: nowrap; }
  .realm-sub { margin-left: 4px; font-weight: 600; color: var(--text-3); }
  .new { font-size: 0.7rem; font-weight: 700; color: var(--on-primary); background: var(--primary); padding: 1px 6px; border-radius: var(--r-xs); }
  .ver { padding: 8px 12px 4px; font-size: 0.76rem; color: var(--text-3); }
  .credit { padding-top: 0; font-size: 0.7rem; }
  .hist { display: flex; gap: 4px; }
  .sq { display: grid; place-items: center; width: 24px; height: 24px; padding: 0; border: 0; border-radius: var(--r-xs); background: var(--surface); color: var(--text-2); }
  .sq:hover:not(:disabled) { background: var(--control); color: var(--text); }
  .sq:disabled { color: var(--text-4); cursor: default; }
  .tabs { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: stretch; height: 70px; border-bottom: 1px solid var(--line); }
  .grp { display: flex; gap: 6px; min-width: 0; }
  .grp.left { justify-content: flex-end; }
  .grp.right { justify-content: flex-start; }
  .emblem { display: grid; place-items: center; width: 168px; padding: 0 14px; border: 0; background: none; }
  .emblem img { height: 62px; width: auto; max-width: 100%; object-fit: contain; filter: drop-shadow(0 4px 8px rgba(0, 0, 0, 0.7)); transition: filter var(--t); }
  .emblem:hover img { filter: drop-shadow(0 4px 8px rgba(0, 0, 0, 0.7)) brightness(1.12); }
  .tab {
    position: relative;
    padding: 0 12px;
    border: 0;
    background: none;
    color: var(--text-2);
    font-family: var(--f-head);
    font-weight: 600;
    font-size: 1rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    white-space: nowrap;
    flex: 0 1 auto;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    transition: color var(--t-fast);
  }
  .tab:hover { color: var(--text); }
  .tab.active { color: var(--accent); }
  .tab.active::after { content: ""; position: absolute; left: 12px; right: 12px; bottom: 0; height: 2px; border-radius: 1px; background: var(--accent); box-shadow: var(--tab-glow); }
  .tab:focus-visible { outline-offset: -4px; }
  .tab-badge { position: relative; top: -8px; margin-left: 3px; display: inline-block; min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px; background: var(--primary); color: var(--on-primary); font-family: var(--f-ui); font-size: 10px; font-weight: 700; line-height: 16px; letter-spacing: 0; text-align: center; vertical-align: top; }
  .spacer { flex: 1; align-self: stretch; }
  .dl { display: flex; align-items: center; gap: 8px; height: 28px; padding: 0 10px; border: 0; border-radius: var(--r-xs); background: var(--surface); color: var(--text-2); font-size: 0.82rem; font-weight: 600; }
  .dl:hover { color: var(--text); }
  .dl-bar { width: 72px; height: 4px; border-radius: 2px; background: var(--control); overflow: hidden; }
  .dl-fill { display: block; height: 100%; background: var(--accent); }
  .bell { width: 36px; height: 36px; color: var(--text-2); }
  .tabs.fit-1 .grp { gap: 0; }
  .tabs.fit-1 .tab { padding: 0 7px; font-size: 0.88rem; letter-spacing: 0.01em; }
  .tabs.fit-1 .tab.active::after { left: 7px; right: 7px; }
  .tabs.fit-1 .emblem { width: 140px; }
  .tabs.fit-2 .grp { gap: 0; }
  .tabs.fit-2 .tab { padding: 0 5px; font-size: 0.8rem; letter-spacing: 0; }
  .tabs.fit-2 .tab.active::after { left: 5px; right: 5px; }
  .tabs.fit-2 .emblem { width: 116px; padding: 0 8px; }
  @media (max-width: 1180px) {
    .grp { gap: 0; }
    .tab { padding: 0 9px; font-size: 0.94rem; }
    .tab.active::after { left: 9px; right: 9px; }
    .emblem { width: 148px; }
  }
  @media (max-width: 1100px) {
    .tab { padding: 0 7px; letter-spacing: 0.01em; font-size: 0.9rem; }
    .tab.active::after { left: 7px; right: 7px; }
    .realm-sub { display: none; }
  }
</style>
