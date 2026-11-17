<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { t, tn } from "$lib/i18n";
  // Browse (category, search results, deals, new) and the wishlist: filters (spec §13.5 #10: owned/unowned, new, on sale,
  // origin, price range) and sorting go to the API (/v1/shop/catalog); "Load more" pages; empty and offline states.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { ShopCategory, ShopOffer, ShopQuery, ShopSort } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import Icon from "../Icon.svelte";
  import Segmented from "../Segmented.svelte";
  import ShopGrid from "./ShopGrid.svelte";

  let { categories }: { categories: ShopCategory[] } = $props();
  let offers = $state<ShopOffer[] | null>(null);
  let total = $state(0);
  let more = $state(false);
  let page = $state(1);
  let err = $state("");
  let minText = $state(shop.query.min ? String(shop.query.min) : "");
  let maxText = $state(shop.query.max ? String(shop.query.max) : "");
  const wishView = $derived(shop.view === "wishlist");
  const cat = $derived(categories.find((c) => c.slug === shop.query.cat));
  const title = $derived(wishView ? t("shop.wishlist") : shop.query.q ? t("browse.results", { q: shop.query.q }) : cat ? cat.name : shop.query.sale ? t("shop.deals") : shop.query.new ? t("badge.newSr") : t("browse.all"));
  const owned = $derived(shop.query.owned === undefined ? "all" : shop.query.owned ? "owned" : "unowned");

  let seq = 0;
  async function load(append = false) {
    const my = ++seq;
    err = "";
    if (!append) {
      offers = null;
      page = 1;
    }
    try {
      if (wishView) {
        const skus = [...shop.wish];
        const list = await Promise.all(skus.map((s) => engine.shopOffer(s).catch(() => null)));
        if (my !== seq) return;
        offers = list.filter((x): x is ShopOffer => !!x);
        total = offers.length;
        more = false;
        return;
      }
      const c = await engine.shopCatalog({ ...shop.query, page });
      if (my !== seq) return;
      shop.offline = !!c.offline;
      shop.remember(c.offers);
      void engine.shopArtEnsure(c.offers.map((o) => o.icon).filter((x): x is string => !!x));
      offers = append ? [...(offers ?? []), ...c.offers] : c.offers;
      total = c.total;
      more = c.hasMore;
    } catch (e) {
      if (my === seq) err = et.shopErrorText(e as engine.CommandError);
    }
  }
  $effect(() => {
    void JSON.stringify(shop.query);
    void shop.view;
    void load();
  });
  function set(p: Partial<ShopQuery>) {
    shop.query = engine.cleanQuery({ ...shop.query, ...p, page: undefined });
  }
  function price() {
    const a = Number(minText) || undefined;
    const b = Number(maxText) || undefined;
    set({ min: a, max: b });
  }
  const SORTS = $derived<{ v: ShopSort; l: string }[]>([
    { v: "featured", l: t("browse.sort.featured") },
    { v: "newest", l: t("browse.sort.newest") },
    { v: "price_asc", l: t("browse.sort.priceAsc") },
    { v: "price_desc", l: t("browse.sort.priceDesc") },
    { v: "name", l: t("browse.sort.name") },
  ]);
  const active = $derived([shop.query.new, shop.query.sale, shop.query.origin, shop.query.min, shop.query.max, shop.query.owned !== undefined ? 1 : undefined].filter(Boolean).length);
</script>

<section class="browse" aria-labelledby="sb-title">
  <div class="head">
    <div>
      <div class="eyebrow">{wishView ? t("shop.yourShop") : cat ? t("shop.category") : t("nav.shop")}</div>
      <h1 id="sb-title" class="h-display">{title}</h1>
      <p class="sub" aria-live="polite">{offers ? tn("browse.items", total) : t("common.loadingDots")}{wishView && offers?.length ? ` · ${t("browse.wishNotify")}` : ""}</p>
    </div>
    {#if !wishView}
      <!-- sort sits with the title (the filter bar no longer wraps it onto a line of its own) -->
      <div class="sortw">
        <label class="sortl" for="sb-sort">{t("browse.sort")}</label>
        <select id="sb-sort" class="input sel" value={shop.query.sort ?? "featured"} onchange={(e) => set({ sort: (e.currentTarget as HTMLSelectElement).value as ShopSort })}>
          {#each SORTS as s}<option value={s.v}>{s.l}</option>{/each}
        </select>
      </div>
    {/if}
  </div>

  {#if !wishView}
    <div class="filters" role="group" aria-label={t("browse.filters")}>
      {#if shop.signedIn}
        <Segmented size="sm" label={t("browse.ownership")} value={owned} options={[{ value: "all", label: t("browse.ownAll") }, { value: "unowned", label: t("browse.notOwned") }, { value: "owned", label: t("badge.owned") }]} onchange={(v) => set({ owned: v === "all" ? undefined : v === "owned" })} />
      {/if}
      <button class="chip" aria-pressed={!!shop.query.new} onclick={() => set({ new: !shop.query.new || undefined })}><Icon name="spark" size={14} />{t("common.new")}</button>
      <button class="chip" aria-pressed={!!shop.query.sale} onclick={() => set({ sale: !shop.query.sale || undefined })}><Icon name="percent" size={14} />{t("browse.onSale")}</button>
      <label class="sr-only" for="sb-origin">{t("browse.origin")}</label>
      <select id="sb-origin" class="input sel" value={shop.query.origin ?? ""} onchange={(e) => set({ origin: ((e.currentTarget as HTMLSelectElement).value || undefined) as ShopQuery["origin"] })}>
        <option value="">{t("browse.originAny")}</option>
        <option value="ascension-custom">{t("browse.originCustom")}</option>
        <option value="blizzard-model">{t("browse.originBlizzard")}</option>
        <option value="bronzebeard">{t("browse.originRealm")}</option>
      </select>
      <span class="range" role="group" aria-label={t("browse.priceRange")}>
        <label class="sr-only" for="sb-min">{t("browse.minLabel")}</label>
        <input id="sb-min" class="input num" inputmode="numeric" placeholder={t("browse.min")} bind:value={minText} onchange={price} />
        <span aria-hidden="true">–</span>
        <label class="sr-only" for="sb-max">{t("browse.maxLabel")}</label>
        <input id="sb-max" class="input num" inputmode="numeric" placeholder={t("browse.max")} bind:value={maxText} onchange={price} />
      </span>
      {#if active}<button class="btn sm ghost" onclick={() => { minText = ""; maxText = ""; shop.query = engine.cleanQuery({ cat: shop.query.cat, q: shop.query.q, sort: shop.query.sort }); }}>{t("browse.clear")}</button>{/if}
    </div>
  {/if}

  {#if err}
    <div class="empty" role="alert"><Icon name="alert" size={24} />{err}<button class="btn sm" onclick={() => load()}>{t("common.tryAgain")}</button></div>
  {:else if !offers}
    <div class="sk">{#each Array(8) as _}<div class="skel card-sk"></div>{/each}</div>
  {:else if !offers.length}
    <div class="empty">
      <Icon name={wishView ? "heart" : "search"} size={28} />
      {#if wishView}<b>{t("browse.wishEmpty")}</b><span>{t("browse.wishEmptyHint")}</span>
      {:else}<b>{t("browse.noMatch")}</b><span>{t("browse.noMatchHint")}</span>{/if}
    </div>
  {:else}
    <ShopGrid {offers} {categories} label={title} onopen={(s) => shop.openOffer(s)} />
    {#if more}<div class="morew"><button class="btn" onclick={() => { page += 1; void load(true); }}>{t("browse.loadMore")}</button></div>{/if}
  {/if}
</section>

<style>
  .browse { display: grid; gap: 14px; }
  .head { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
  .head > div:first-child { flex: 1; min-width: 0; }
  .sortw { display: flex; align-items: center; gap: 8px; }
  .head h1 { margin: 2px 0 0; font-size: 1.5rem; }
  .sub { margin: 2px 0 0; color: var(--text-3); font-size: 0.86rem; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 10px 12px; border-radius: var(--r-s); background: var(--surface); }
  .chip { height: 28px; }
  .sel { width: auto; height: 30px; font-size: 0.86rem; background-color: var(--bg-raised); }
  .range { display: inline-flex; align-items: center; gap: 4px; color: var(--text-3); }
  .range .input { width: 66px; height: 30px; font-size: 0.86rem; background: var(--bg-raised); }
  .sortl { font-size: 0.84rem; color: var(--text-2); }
  .sk { display: grid; grid-template-columns: repeat(auto-fill, minmax(178px, 1fr)); gap: 14px; }
  .card-sk { height: 214px; }
  .empty { border-radius: var(--r-s); background: var(--surface); }
  .empty b { color: var(--text); }
  .morew { display: grid; place-items: center; padding: 8px; }
</style>
