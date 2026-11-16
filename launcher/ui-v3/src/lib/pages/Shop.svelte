<script lang="ts">
  // Shop page (P20.16, spec §13.4 + §13.5): left category rail (VanityStore category icons from the client), a header
  // with search + suggestions, the cart and the TEST label, and one of the views: Home (rotating featured banner, sale
  // countdowns, new, categories, updates), Browse (filters, sort, grid), Detail, Wishlist, Orders & history, Points.
  // Everything comes from bb-api through the shell (/v1/shop/*); the mock engine mirrors it for review and tests.
  import { app } from "$lib/app.svelte";
  import { artFallback, shopCat } from "$lib/art";
  import * as engine from "$lib/engine";
  import type { ShopCatalog, ShopCategory } from "$lib/engine";
  import { catTree, shop } from "$lib/shop.svelte";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";
  import SearchBox from "$lib/components/shop/SearchBox.svelte";
  import ShopHome from "$lib/components/shop/ShopHome.svelte";
  import ShopBrowse from "$lib/components/shop/ShopBrowse.svelte";
  import ShopDetail from "$lib/components/shop/ShopDetail.svelte";
  import ShopOrders from "$lib/components/shop/ShopOrders.svelte";
  import ShopPoints from "$lib/components/shop/ShopPoints.svelte";
  import CheckoutDialog from "$lib/components/shop/CheckoutDialog.svelte";

  let base = $state<ShopCatalog | null>(null);
  let loadErr = $state<string>("");
  const cats = $derived<ShopCategory[]>([...(base?.categories ?? [])].sort((a, b) => a.sort - b.sort));
  /** the rail: top-level categories with their sub-categories (no dynamic New/Deals duplicates, no empty categories) */
  const tree = $derived(catTree(cats));
  /** what Home's category tiles and every other view may link to */
  const browsable = $derived(tree.flatMap((n) => [n.c, ...n.kids]));

  async function load() {
    loadErr = "";
    try {
      base = await engine.shopCatalog({});
      shop.offline = !!base.offline;
      shop.remember(base.offers);
      void engine.shopArtEnsure(base.offers.map((o) => o.icon).filter((x): x is string => !!x), base.offers.map((o) => o.art).filter((x): x is string => !!x));
    } catch (e) {
      loadErr = engine.shopErrorText(e as engine.CommandError);
    }
  }
  onMount(() => {
    void load();
    void shop.refreshWallet();
    void engine.shopNoticesPoll();
    const start = () => shop.cart.length && (shop.checkout = { lines: [...shop.cart], gift: false, fromCart: true });
    window.addEventListener("bb-gamepad-start", start);
    return () => window.removeEventListener("bb-gamepad-start", start);
  });

  const NAV: { id: typeof shop.view; label: string; icon: "heart" | "receipt" | "coins" }[] = [
    { id: "wishlist", label: "Wishlist", icon: "heart" },
    { id: "orders", label: "Orders & history", icon: "receipt" },
    { id: "points", label: "Buy points", icon: "coins" },
  ];
  const isCat = (slug: string) => shop.view === "browse" && shop.query.cat === slug && !shop.query.q;
  const plain = $derived(shop.view === "browse" && !shop.query.cat && !shop.query.q);
  const isNew = $derived(plain && !!shop.query.new && !shop.query.sale);
  const isDeals = $derived(plain && !!shop.query.sale && !shop.query.new);
  const isAll = $derived(plain && !shop.query.new && !shop.query.sale);
  function keyNav(e: KeyboardEvent) {
    // ↑/↓ inside the rail (it is a list of buttons; Tab leaves it)
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const list = [...(e.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>("button")];
    const i = list.indexOf(document.activeElement as HTMLButtonElement);
    if (i < 0) return;
    e.preventDefault();
    list[(i + (e.key === "ArrowDown" ? 1 : list.length - 1)) % list.length].focus();
  }
  function onKey(e: KeyboardEvent) {
    // Esc / controller B: one step back (detail -> previous view)
    if (e.key === "Escape" && shop.view === "detail" && !shop.checkout && !e.defaultPrevented) {
      e.preventDefault();
      shop.open(shop.query.cat || shop.query.q || shop.query.sale || shop.query.new ? "browse" : "home");
    }
  }
</script>

<svelte:window onkeydown={onKey} />

<div class="shop">
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions (arrow keys move between the rail's buttons) -->
  <nav class="rail" aria-label="Shop sections" onkeydown={keyNav}>
    <button class="ri" class:on={shop.view === "home"} aria-current={shop.view === "home" ? "page" : undefined} onclick={() => shop.open("home", {})}>
      <span class="ci"><img src={shopCat("featured")} use:artFallback alt="" /></span><span class="rl">Featured</span>
    </button>
    <button class="ri" class:on={isAll} aria-current={isAll ? "page" : undefined} onclick={() => shop.open("browse", { sort: "featured" })}>
      <span class="ci"><img src={shopCat("wow")} use:artFallback alt="" /></span><span class="rl">All items</span>
    </button>
    <button class="ri" class:on={isNew} aria-current={isNew ? "page" : undefined} onclick={() => shop.open("browse", { new: true, sort: "newest" })}>
      <span class="ci"><img src={shopCat("hot")} use:artFallback alt="" /></span><span class="rl">New</span>
    </button>
    <button class="ri" class:on={isDeals} aria-current={isDeals ? "page" : undefined} onclick={() => shop.open("browse", { sale: true })}>
      <span class="ci"><img src={shopCat("sale")} use:artFallback alt="" /></span><span class="rl">Deals</span>
    </button>
    <div class="rh" role="presentation">Categories</div>
    {#if !base && !loadErr}
      {#each [0, 1, 2, 3, 4, 5] as _}<div class="skel rs"></div>{/each}
    {/if}
    {#each tree as n (n.c.id)}
      <button class="ri" class:on={isCat(n.c.slug)} class:open={n.kids.some((k) => isCat(k.slug))} aria-current={isCat(n.c.slug) ? "page" : undefined} onclick={() => shop.open("browse", { cat: n.c.slug })}>
        <span class="ci"><img src={shopCat(n.c.icon)} use:artFallback alt="" /></span><span class="rl">{n.c.name}</span>{#if n.c.count != null}<span class="cnt num" aria-label={`${n.c.count} items`}>{n.c.count}</span>{/if}
      </button>
      {#if n.kids.length}
        <div class="kids" role="presentation">
          {#each n.kids as k (k.id)}
            <button class="ri sub" class:on={isCat(k.slug)} aria-current={isCat(k.slug) ? "page" : undefined} onclick={() => shop.open("browse", { cat: k.slug })}>
              <span class="rl">{k.name}</span>{#if k.count != null}<span class="cnt num" aria-label={`${k.count} items`}>{k.count}</span>{/if}
            </button>
          {/each}
        </div>
      {/if}
    {/each}
    {#if shop.signedIn}
      <div class="rh" role="presentation">Your shop</div>
      {#each NAV as n}
        <button class="ri" class:on={shop.view === n.id} aria-current={shop.view === n.id ? "page" : undefined} onclick={() => shop.open(n.id)}>
          <span class="ci gl"><Icon name={n.icon} size={17} /></span><span class="rl">{n.label}</span>{#if n.id === "wishlist" && shop.wish.size}<span class="cnt num">{shop.wish.size}</span>{/if}
        </button>
      {/each}
    {/if}
  </nav>

  <div class="main">
    <header class="top">
      <SearchBox />
      <span class="grow"></span>
      {#if shop.testMode}<span class="testpill" title="The account server runs the mock payment provider: no real money is ever charged."><Icon name="alert" size={13} />Test mode</span>{/if}
      <button class="btn cartbtn" disabled={!shop.signedIn} onclick={() => (shop.checkout = { lines: [...shop.cart], gift: false, fromCart: true })}>
        <Icon name="cart" size={17} /><span>Cart</span>{#if shop.cart.length}<span class="cc num">{shop.cart.length}</span><span class="sr-only"> item{shop.cart.length === 1 ? "" : "s"}</span>{/if}
      </button>
    </header>

    {#if shop.offline}
      <p class="banner warn" role="status"><Icon name="cloud" size={16} /><span><b>Offline.</b> The account server can't be reached: you are looking at the shop as it was{base?.cachedAt ? ` at ${new Date(base.cachedAt).toLocaleString("en-GB", { hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" })}` : ""}. Buying is off until it is back.</span><button class="btn sm" onclick={load}>Retry</button></p>
    {/if}
    {#if !shop.signedIn}
      <p class="banner" role="status"><Icon name="user" size={16} /><span>You are browsing without an account. Sign in to see what you own, keep a wishlist and buy.</span></p>
    {/if}
    {#if shop.available === false}
      <h1 class="sr-only">Shop</h1>
      <div class="empty big" role="status"><Icon name="store" size={30} /><b>The shop isn't open on this server yet.</b><span>{engine.shopErrorText(shop.configError)}</span></div>
    {:else if loadErr && !base}
      <div class="empty big" role="alert"><Icon name="alert" size={28} /><b>The shop could not be loaded.</b><span>{loadErr}</span><button class="btn" onclick={load}>Try again</button></div>
    {:else if shop.view === "home"}
      <ShopHome catalog={base} categories={browsable} />
    {:else if shop.view === "browse" || shop.view === "wishlist"}
      <ShopBrowse categories={cats} />
    {:else if shop.view === "detail" && shop.detailSku}
      <ShopDetail sku={shop.detailSku} categories={cats} />
    {:else if shop.view === "orders"}
      <ShopOrders />
    {:else if shop.view === "points"}
      <ShopPoints />
    {/if}
  </div>
</div>

{#if shop.checkout}<CheckoutDialog />{/if}

<style>
  .shop { display: grid; grid-template-columns: 208px minmax(0, 1fr); gap: 22px; padding: 4px 8px 32px 0; align-items: start; }
  /* sticky, and scrolls on its own when it is taller than the window (1040x680: "Your shop" stays reachable) */
  .rail { position: sticky; top: 0; display: grid; gap: 1px; align-content: start; padding: 6px 4px 6px 0; max-height: calc(100vh - 150px); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
  .rh { margin: 14px 10px 4px; font-family: var(--f-head); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  .ri { display: flex; align-items: center; gap: 10px; height: 38px; padding: 0 10px; border: 0; border-radius: var(--r-xs); background: none; color: var(--text-2); text-align: left; font-family: var(--f-ctl); font-size: 0.9rem; font-weight: 600; transition: background var(--t-fast), color var(--t-fast); }
  .ri:hover { background: rgba(255, 255, 255, 0.05); color: var(--text); }
  .ri.on { background: var(--control); color: var(--text); box-shadow: inset 3px 0 0 var(--accent); }
  .ri.open { color: var(--text); }
  /* sub-categories: under the parent's label, on a guide line from the parent's icon; long names wrap, never cut */
  .kids { display: grid; gap: 1px; margin: 0 0 4px 22px; padding-left: 14px; border-left: 1px solid var(--line-2); }
  .ri.sub { height: auto; min-height: 32px; padding: 6px 10px; font-size: 0.85rem; font-weight: 500; color: var(--text-3); }
  .ri.sub .rl { white-space: normal; line-height: 1.25; }
  .ri.sub:hover { color: var(--text); }
  .ri.sub.on { color: var(--text); }
  .ci { display: grid; place-items: center; width: 26px; height: 26px; flex: none; border-radius: 50%; overflow: hidden; background: var(--surface); }
  .ci img { width: 100%; height: 100%; }
  .ci.gl { color: var(--text-2); background: var(--surface); }
  .ri.on .ci.gl { color: var(--accent); }
  .ri.on .cnt { color: var(--text-2); } /* contrast on the selected row's background */
  .rl { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cnt { flex: none; min-width: 26px; text-align: right; font-size: 0.76rem; color: var(--text-3); font-weight: 500; font-variant-numeric: tabular-nums; }
  .rs { height: 30px; margin: 4px 10px; }
  .main { min-width: 0; display: grid; gap: 16px; align-content: start; }
  .top { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .grow { margin-left: auto; } /* the search box grows to its max width first */
  .testpill { display: inline-flex; align-items: center; gap: 6px; height: 26px; padding: 0 10px; border-radius: var(--r-xs); background: color-mix(in srgb, var(--warn) 18%, var(--bg-raised)); color: var(--warn); font-family: var(--f-head); font-size: 0.72rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; }
  .cartbtn { position: relative; --h: 36px; }
  .cc { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--primary); color: var(--on-primary); font-size: 0.72rem; font-weight: 700; line-height: 18px; text-align: center; }
  .banner { display: flex; align-items: center; gap: 10px; margin: 0; padding: 10px 14px; border-radius: var(--r-s); background: var(--surface); color: var(--text-2); font-size: 0.9rem; }
  .banner b { color: var(--text); }
  .banner span { flex: 1; }
  .banner.warn { background: color-mix(in srgb, var(--warn) 10%, var(--surface)); }
  .banner.warn :global(svg) { color: var(--warn); }
  .empty.big { padding: 60px 20px; border-radius: var(--r-s); background: var(--surface); color: var(--text-2); }
  .empty.big b { color: var(--text); font-size: 1.05rem; }
  @container page (max-width: 860px) {
    .shop { grid-template-columns: 184px minmax(0, 1fr); gap: 14px; }
    .ri { font-size: 0.84rem; gap: 8px; padding: 0 8px; }
    .ri.sub { padding: 6px 8px; }
    .kids { margin-left: 20px; padding-left: 10px; }
  }
</style>
