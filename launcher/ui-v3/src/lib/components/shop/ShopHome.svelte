<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { shortDate } from "$lib/format";
  import { t, tn } from "$lib/i18n";
  // Shop home: the rotating featured banner (offers flagged `featured`; the captured store's mount renders when one
  // matches, else the store banner art, D-036), current sales with their real end times (spec §13.6: no resetting
  // countdowns), new items, category tiles and the account's shop updates (deliveries, gifts, refunds, sales).
  import { app } from "$lib/app.svelte";
  import { artFallback, shopCat, shopEventArt, shopIcon, shopSide, art } from "$lib/art";
  import * as engine from "$lib/engine";
  import type { ShopCatalog, ShopCategory, ShopOffer } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import Icon from "../Icon.svelte";
  import Price from "./Price.svelte";
  import ShopGrid from "./ShopGrid.svelte";
  import ProductArt from "./ProductArt.svelte";
  import { qClass } from "./quality";

  let { catalog, categories }: { catalog: ShopCatalog | null; categories: ShopCategory[] } = $props();
  const offers = $derived(catalog?.offers ?? []);
  const featured = $derived(offers.filter((o) => o.flags.includes("featured")).slice(0, 5));
  const sales = $derived(offers.filter((o) => engine.salePct(o) && (!o.sale || et.countdown(o.sale.endsAt, app.now) !== "ended")).slice(0, 4));
  const fresh = $derived(offers.filter((o) => o.flags.includes("new")).slice(0, 4));
  let idx = $state(0);
  let hover = $state(false);
  let paused = $state(false);
  const cur = $derived<ShopOffer | undefined>(featured[idx % Math.max(1, featured.length)]);
  const catOf = (o: ShopOffer) => engine.categoryOf(categories, o);

  /** the tiles: top-level categories only (their sub-categories are one click further, in the rail and the browse view) */
  const tops = $derived(categories.filter((c) => c.parentId == null && !c.parentSlug));

  onMount(() => {
    const timer = setInterval(() => {
      if (document.visibilityState !== "visible" || hover || paused || app.reducedMotion || app.freeze || featured.length < 2) return;
      idx = (idx + 1) % featured.length;
    }, 7000);
    return () => clearInterval(timer);
  });
  const go = (d: number) => (idx = (idx + d + featured.length) % featured.length);
  const noticeName = (n: engine.ShopNotice) => n.name ?? (n.sku ? shop.nameOf(n.sku) : "");
</script>

<div class="home">
  <h1 class="sr-only">{t("notice.default.title")}</h1>
  <section class="banner" aria-roledescription={t("home.carousel")} aria-label={t("sh.featured")} onpointerenter={() => (hover = true)} onpointerleave={() => (hover = false)}>
    <div class="bg" aria-hidden="true">{#key cur?.sku}<img src={shopEventArt(cur?.sale?.label)} use:artFallback={art("ls-blackwing-lair")} alt="" />{/key}</div>
    {#if cur}
      {#key cur.sku}
        <div class="slide" in:fade={{ duration: app.reducedMotion ? 0 : 260 }}>
          <div class="promo" aria-hidden="true"><ProductArt offer={cur} category={catOf(cur)} size="hero" /></div>
          <div class="copy" aria-live="polite">
            <span class="kick">{cur.sale ? cur.sale.label : catOf(cur)?.name ?? t("browse.sort.featured")}</span>
            <h2 class={qClass(cur.quality)}>{cur.name}</h2>
            <p>{cur.flags.includes("account_unlock") ? t("sh.unlockAll") : cur.kind === "bundle" ? t("sh.bundle") : t("sh.delivered")}</p>
            <div class="buy">
              <Price dp={cur.priceDp} list={cur.listPriceDp} size="lg" />
              {#if cur.sale && et.countdown(cur.sale.endsAt, app.now) !== "ended"}<span class="ends num"><Icon name="timer" size={14} />{t("sh.endsIn", { t: et.countdown(cur.sale.endsAt, app.now) })}</span>{/if}
            </div>
            <div class="cta">
              <button class="btn primary lg" onclick={() => shop.openOffer(cur.sku)}>{t("sh.viewItem")}</button>
              {#if cur.owned}<span class="ownedtag"><Icon name="checkCircle" size={16} />{t("badge.owned")}</span>{:else}<button class="btn lg ghosted" disabled={!shop.buyState(cur).can} title={shop.buyState(cur).reason} onclick={() => shop.addToCart(cur)}><Icon name="cart" size={17} />{t("detail.addToCart")}</button>{/if}
            </div>
          </div>
        </div>
      {/key}
      {#if featured.length > 1}
        <button class="arrow l" aria-label={t("sh.prev")} onclick={() => go(-1)}><Icon name="chevLeft" size={18} /></button>
        <button class="arrow r" aria-label={t("sh.next")} onclick={() => go(1)}><Icon name="chevRight" size={18} /></button>
        <div class="dots" role="tablist" aria-label={t("sh.featured")}>
          {#each featured as f, i (f.sku)}
            <button role="tab" aria-selected={i === idx} aria-label={f.name} class:on={i === idx} onclick={() => (idx = i)}><img src={f.icon ? shopIcon(f.icon) : shopCat(f.kind === "service" ? "services" : "featured")} use:artFallback alt="" /></button>
          {/each}
        </div>
        <button class="pause" aria-label={paused ? t("sh.playRotation") : t("sh.pauseRotation")} aria-pressed={paused} onclick={() => (paused = !paused)}><Icon name={paused ? "play" : "pause"} size={12} stroke={2.4} /></button>
      {/if}
    {:else if catalog}
      <div class="copy"><span class="kick">{t("notice.default.title")}</span><h2>{t("sh.emptyTitle")}</h2><p>{t("sh.emptyBody")}</p><div class="cta"><button class="btn primary lg" onclick={() => shop.open("browse", { sort: "featured" })}>{t("sh.browseAll")}</button></div></div>
    {:else}
      <div class="skel fill"></div>
    {/if}
  </section>

  {#if shop.signedIn && shop.notices.length}
    <section class="updates" aria-labelledby="sh-upd">
      <div class="rowh"><h2 id="sh-upd">{t("sh.updates")}{#if shop.unseen}<span class="dotn num">{t("sh.newCount", { n: shop.unseen })}</span>{/if}</h2><span class="grow"></span>{#if shop.unseen}<button class="btn sm" onclick={() => shop.markSeen()}>{t("notif.markRead")}</button>{/if}</div>
      <ul>
        {#each shop.notices.slice(0, 4) as n (n.id)}
          {@const nt = et.noticeText(n, noticeName(n) ? [noticeName(n)] : [])}
          <li class:unseen={!n.seenAt}>
            <Icon name={n.kind === "delivered" ? "package" : n.kind === "gift" ? "gift" : n.kind === "sale" ? "percent" : "coins"} size={17} />
            <span class="ut"><b>{nt.title}</b><span>{nt.body}</span></span>
            <time class="num">{shortDate(n.createdAt)}</time>
            {#if n.orderId}<button class="btn sm ghost" onclick={() => shop.open("orders")}>{t("sh.order")}</button>{:else if n.sku}<button class="btn sm ghost" onclick={() => shop.openOffer(n.sku!)}>{t("sh.view")}</button>{/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if sales.length}
    <section aria-labelledby="sh-sale">
      <div class="rowh"><h2 id="sh-sale">{t("sh.onSale")}</h2><span class="grow"></span><button class="btn sm" onclick={() => shop.open("browse", { sale: true })}>{t("sh.allDeals")}</button></div>
      <ShopGrid offers={sales} {categories} label={t("sh.onSale")} onopen={(s) => shop.openOffer(s)} />
    </section>
  {/if}

  {#if fresh.length}
    <section aria-labelledby="sh-new">
      <div class="rowh"><h2 id="sh-new">{t("badge.newSr")}</h2><span class="grow"></span><button class="btn sm" onclick={() => shop.open("browse", { new: true, sort: "newest" })}>{t("sh.allNew")}</button></div>
      <ShopGrid offers={fresh} {categories} label={t("badge.newSr")} onopen={(s) => shop.openOffer(s)} />
    </section>
  {/if}

  {#if !featured.length && !sales.length && !fresh.length && offers.length}
    <section aria-labelledby="sh-all">
      <div class="rowh"><h2 id="sh-all">{t("sh.fromShop")}</h2><span class="grow"></span><button class="btn sm" onclick={() => shop.open("browse", { sort: "featured" })}>{t("browse.all")}</button></div>
      <ShopGrid offers={offers.slice(0, 8)} {categories} label={t("sh.fromShop")} onopen={(s) => shop.openOffer(s)} />
    </section>
  {/if}

  {#if tops.length}
    <section aria-labelledby="sh-cat">
      <div class="rowh"><h2 id="sh-cat">{t("sh.categories")}</h2></div>
      <div class="tiles">
        {#each tops as c (c.id)}
          <button class="tile" onclick={() => shop.open("browse", { cat: c.slug })}>
            <span class="tart" aria-hidden="true"><img src={shopSide(c.slug)} use:artFallback alt="" loading="lazy" /></span>
            <span class="tn">{c.name}</span>
            {#if c.count != null}<span class="tc num">{tn("browse.items", c.count)}</span>{/if}
          </button>
        {/each}
      </div>
    </section>
  {/if}
</div>

<style>
  .home { display: grid; gap: 26px; }
  .banner { position: relative; height: 340px; border-radius: var(--r-s); overflow: hidden; background: var(--ink-0); isolation: isolate; }
  .bg { position: absolute; inset: 0; }
  .bg img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 30%; opacity: 0.55; }
  .bg::after { content: ""; position: absolute; inset: 0; background: linear-gradient(90deg, color-mix(in srgb, var(--scrim) 94%, transparent) 0%, color-mix(in srgb, var(--scrim) 78%, transparent) 42%, color-mix(in srgb, var(--panel-game) 35%, transparent) 75%, transparent 100%); }
  .slide { position: absolute; inset: 0; }
  .promo { position: absolute; right: 0; top: 0; bottom: 0; width: 62%; -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 30%); mask-image: linear-gradient(90deg, transparent 0%, #000 30%); }
  .promo > :global(.pa) { position: absolute; inset: 0; min-height: 0; }
  .promo :global(.pa-chip), .promo :global(.pa-big) { display: none; }
  .copy { position: absolute; left: 0; top: 0; bottom: 0; width: min(52%, 470px); display: flex; flex-direction: column; justify-content: center; padding: 0 28px 34px 56px; }
  .kick { font-family: var(--f-head); font-size: 0.74rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: var(--accent); }
  h2 { margin: 6px 0 6px; font-size: 1.62rem; font-weight: 700; line-height: 1.15; text-shadow: 0 1px 12px rgba(0, 0, 0, 0.6); }
  .copy p { margin: 0 0 14px; color: rgba(255, 255, 255, 0.82); font-size: 0.95rem; text-shadow: 0 1px 8px rgba(0, 0, 0, 0.6); }
  .buy { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; }
  .ends { display: inline-flex; align-items: center; white-space: nowrap; gap: 5px; height: 26px; padding: 0 9px; border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 60%, transparent); color: var(--accent); font-size: 0.82rem; font-weight: 600; }
  .cta { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
  .ghosted { border-color: rgba(255, 255, 255, 0.4); background: color-mix(in srgb, var(--scrim) 45%, transparent); }
  .ghosted:hover:not(:disabled) { border-color: #fff; background: color-mix(in srgb, var(--scrim) 65%, transparent); }
  .ownedtag { display: inline-flex; align-items: center; gap: 6px; color: var(--ok); font-weight: 600; }
  .arrow { position: absolute; top: 50%; transform: translateY(-50%); display: grid; place-items: center; width: 26px; height: 56px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.45); border-radius: var(--r-s); background: color-mix(in srgb, var(--scrim) 50%, transparent); color: #fff; }
  .arrow:hover { border-color: #fff; background: color-mix(in srgb, var(--scrim) 80%, transparent); }
  .arrow.l { left: 14px; }
  .arrow.r { right: 14px; }
  .dots { position: absolute; right: 50px; bottom: 14px; display: flex; gap: 6px; align-items: center; }
  .dots [role="tab"] { width: 34px; height: 34px; padding: 0; border: 2px solid rgba(255, 255, 255, 0.25); border-radius: var(--r-xs); overflow: hidden; background: var(--surface); opacity: 0.75; transition: opacity var(--t-fast), border-color var(--t-fast); }
  .dots [role="tab"] img { width: 100%; height: 100%; }
  .dots [role="tab"].on, .dots [role="tab"]:hover { opacity: 1; border-color: var(--accent); }
  .pause { position: absolute; right: 18px; bottom: 19px; display: grid; place-items: center; width: 24px; height: 24px; padding: 0; border: 1px solid rgba(255, 255, 255, 0.45); border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 60%, transparent); color: #fff; }
  .fill { position: absolute; inset: 0; }
  .rowh { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .rowh h2 { margin: 0; font-size: 1.2rem; font-weight: 700; color: var(--text); text-shadow: none; display: flex; align-items: center; gap: 10px; }
  .grow { flex: 1; }
  .dotn { padding: 1px 7px; border-radius: 9px; background: var(--primary); color: var(--on-primary); font-family: var(--f-ui); font-size: 0.72rem; font-weight: 700; }
  .updates ul { list-style: none; margin: 0; padding: 0; border-radius: var(--r-s); background: var(--surface); }
  .updates li { display: flex; align-items: center; gap: 12px; padding: 10px 14px; }
  .updates li + li { border-top: 1px solid var(--line); }
  .updates li > :global(svg) { color: var(--text-3); flex: none; }
  .updates li.unseen > :global(svg) { color: var(--accent); }
  .ut { flex: 1; min-width: 0; display: grid; font-size: 0.86rem; color: var(--text-2); }
  .ut b { color: var(--text); font-weight: 600; }
  .ut span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  time { font-size: 0.8rem; color: var(--text-3); }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
  .tile { position: relative; display: grid; align-content: end; gap: 2px; height: 120px; padding: 12px 14px; border: 0; border-radius: var(--r-s); overflow: hidden; background: linear-gradient(160deg, var(--surface-2), var(--tint-hero)); color: var(--text); text-align: left; transition: transform var(--t) var(--ease), background var(--t-fast); }
  .tile:hover { transform: translateY(-2px); }
  .tart { position: absolute; right: -6px; top: -4px; width: 96px; height: 96px; }
  .tart img { width: 100%; height: 100%; object-fit: contain; filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.5)); transition: transform var(--t) var(--ease); }
  .tile:hover .tart img { transform: scale(1.06) rotate(-2deg); }
  .tn { position: relative; font-family: var(--f-head); font-weight: 700; font-size: 0.95rem; }
  .tc { position: relative; font-size: 0.78rem; color: var(--text-2); }
  @container page (max-width: 860px) { .copy { width: 60%; padding-left: 48px; } .banner { height: 280px; } }
</style>
