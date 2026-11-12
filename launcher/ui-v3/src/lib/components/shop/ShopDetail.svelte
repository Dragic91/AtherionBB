<script lang="ts">
  // Offer detail: preview (the item's collection artwork or icon from the player's client, the captured store render
  // when there is one), price with the sale's real end time, what you get and how it is delivered, bundle contents
  // with owned lines struck through (spec §6.5), and the actions: Buy now (one confirmation), Add to cart, Gift,
  // Wishlist, and "Preview in game" when the API says the item has a model (bb-api queues a try-on that the worldserver
  // shows at the character's next login; there is no 3D viewer in the launcher, spec §13.3).
  import { app } from "$lib/app.svelte";
  import { artFallback, shopArt, shopIcon } from "$lib/art";
  import * as engine from "$lib/engine";
  import type { ShopCategory, ShopOfferDetail } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import Icon from "../Icon.svelte";
  import Price from "./Price.svelte";
  import ProductArt from "./ProductArt.svelte";
  import { KIND_LABEL, qClass } from "./quality";

  let { sku, categories }: { sku: string; categories: ShopCategory[] } = $props();
  let o = $state<ShopOfferDetail | null>(null);
  let err = $state("");
  $effect(() => {
    const s = sku;
    o = null;
    err = "";
    engine
      .shopOffer(s)
      .then((d) => {
        o = d;
        shop.remember([d]);
        void engine.shopArtEnsure([d.icon, ...(d.lines ?? []).map((l) => l.icon)].filter((x): x is string => !!x), d.art ? [d.art] : []);
      })
      .catch((e) => (err = engine.shopErrorText(e)));
  });
  const cat = $derived(o ? engine.categoryOf(categories, o) : undefined);
  const badges = $derived(o ? engine.offerBadges(o, { now: app.now }) : []);
  const bs = $derived(o ? shop.buyState(o) : null);
  const gs = $derived(o ? shop.buyState(o, true) : null);
  const left = $derived(o?.sale ? engine.countdown(o.sale.endsAt, app.now) : "");
  const delivery = $derived.by(() => {
    if (!o) return "";
    if (o.kind === "service") return "Applied to the character you pick, the next time it logs in (log out first if it is online).";
    if (o.kind === "bundle") return "Every item is delivered at once; anything you already own is skipped and taken off the price.";
    if (o.flags.includes("account_unlock")) return "Unlocks in your Vanity Collection for every character on your account, within seconds.";
    return "Put in the bags of the character you pick when it is online, otherwise sent by in-game mail.";
  });
  const ORIGIN: Record<string, string> = { "ascension-custom": "Ascension custom model", "blizzard-model": "Blizzard model", bronzebeard: "Bronzebeard" };
  const quick = () => o && (shop.checkout = { lines: [o], gift: false, fromCart: false });
  const gift = () => o && (shop.checkout = { lines: [o], gift: true, fromCart: false });
  async function previewInGame() {
    if (!o) return;
    try {
      await engine.shopPreviewInGame(o.sku);
      app.toast("success", `${o.name}: the preview shows on your character the next time you log in.`);
    } catch (e) {
      app.toast("error", engine.shopErrorText(e as engine.CommandError));
    }
  }
</script>

<div class="detail">
  <nav class="crumbs" aria-label="Breadcrumb">
    <button onclick={() => shop.open("home", {})}>Shop</button><Icon name="chevRight" size={13} />
    {#if cat}<button onclick={() => shop.open("browse", { cat: cat!.slug })}>{cat.name}</button><Icon name="chevRight" size={13} />{/if}
    <span aria-current="page">{o?.name ?? "…"}</span>
  </nav>

  {#if err}
    <div class="empty" role="alert"><Icon name="alert" size={24} />{err}<button class="btn sm" onclick={() => shop.open("home")}>Back to the shop</button></div>
  {:else if !o}
    <div class="cols"><div class="skel pv-sk"></div><div class="skel info-sk"></div></div>
  {:else}
    <div class="cols">
      <div class="preview" role="img" aria-label={`Preview of ${o.name}`}>
        <ProductArt offer={o} category={cat} size="hero" />
        {#if shopArt(o.art)}<img class="pv-art" src={shopArt(o.art)} use:artFallback alt="" />{/if}
        <span class="pv-note">Art from your own game client and the Bronzebeard art feed</span>
      </div>

      <div class="info">
        <div class="kind">{cat?.name ?? KIND_LABEL[o.kind]} · {KIND_LABEL[o.kind]}</div>
        <h1 class={qClass(o.quality)}>{o.name}</h1>
        {#if badges.length}<div class="badges">{#each badges as b (b.id)}<span class="b b-{b.id}" title={b.sr}>{b.label}</span>{/each}</div>{/if}

        <div class="pricebox">
          <Price dp={o.priceDp} list={o.listPriceDp} vp={o.priceVp} size="lg" />
          {#if o.sale && left !== "ended"}
            <span class="sale"><b>{o.sale.label}</b><span class="num"><Icon name="timer" size={13} />ends in {left} · {new Date(o.sale.endsAt).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span></span>
          {/if}
          {#if o.availableTo}<span class="lim"><Icon name="clock" size={13} />Available until {new Date(o.availableTo).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}</span>{/if}
        </div>

        <div class="actions">
          {#if o.owned}
            <span class="owned"><Icon name="checkCircle" size={18} />You own this</span>
          {:else}
            <button class="btn primary lg" disabled={!bs?.can} onclick={quick}>Buy now</button>
            <button class="btn lg" disabled={!bs?.can || shop.inCart(o.sku)} onclick={() => o && shop.addToCart(o)}><Icon name="cart" size={17} />{shop.inCart(o.sku) ? "In your cart" : "Add to cart"}</button>
          {/if}
          {#if o.flags.includes("gift_ok")}<button class="btn lg" disabled={!gs?.can} onclick={gift}><Icon name="gift" size={17} />Send as a gift</button>{/if}
          {#if o.preview?.kind === "model" && shop.signedIn}<button class="btn lg" onclick={previewInGame}><Icon name="eye" size={17} />Preview in game</button>{/if}
          <button class="icon-btn solid heart" class:on={shop.wish.has(o.sku)} aria-pressed={shop.wish.has(o.sku)} aria-label={shop.wish.has(o.sku) ? "Remove from wishlist" : "Add to wishlist"} title="Wishlist" onclick={() => o && shop.toggleWish(o)}><Icon name="heart" size={18} class="hi" /></button>
        </div>
        {#if !o.owned && bs && !bs.can}<p class="why" role="note"><Icon name="info" size={15} />{bs.reason}</p>{/if}

        <dl class="facts">
          <div><dt>Delivery</dt><dd>{delivery}</dd></div>
          {#if o.flags.includes("account_unlock")}<div><dt>Scope</dt><dd>All characters on your account (account-wide unlock)</dd></div>{/if}
          <div><dt>Origin</dt><dd>{ORIGIN[o.origin] ?? o.origin}</dd></div>
          {#if o.maxPerAccount}<div><dt>Limit</dt><dd>{o.maxPerAccount} per account</dd></div>{/if}
          {#if o.flags.includes("refund_ok")}<div><dt>Refunds</dt><dd>Can be requested within 14 days while unused</dd></div>{/if}
        </dl>

        {#if o.tooltip?.length}
          <div class="tooltip" aria-label="Item tooltip">
            <b class={qClass(o.quality)}>{o.name}</b>
            {#each o.tooltip as line}<span>{line}</span>{/each}
          </div>
        {/if}

        {#if o.lines?.length}
          <h2 class="caps lh">This bundle includes</h2>
          <ul class="lines">
            {#each o.lines as l (l.sku)}
              <li class:own={l.owned}>
                <span class="li-icon {qClass(l.quality)}"><img src={shopIcon(l.icon)} use:artFallback alt="" /></span>
                <span class="ln {qClass(l.quality)}">{#if l.owned}<s>{l.name}</s>{:else}{l.name}{/if}</span>
                {#if l.owned}<span class="lo">Owned · not charged</span>{:else if l.priceDp != null}<span class="lp num">{l.priceDp} DP alone</span>{/if}
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </div>
  {/if}
</div>

<style>
  .detail { display: grid; gap: 14px; }
  .crumbs { display: flex; align-items: center; gap: 6px; font-size: 0.86rem; color: var(--text-3); }
  .crumbs button { border: 0; background: none; padding: 0; color: var(--text-2); }
  .crumbs button:hover { color: var(--text); text-decoration: underline; text-underline-offset: 3px; }
  .crumbs span { color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cols { display: grid; grid-template-columns: minmax(300px, 1.25fr) minmax(0, 1fr); gap: 24px; align-items: start; }
  .pv-sk { height: 360px; }
  .info-sk { height: 360px; }
  .preview { position: relative; height: 440px; border-radius: var(--r-s); overflow: hidden; box-shadow: var(--shadow-1); }
  .preview > :global(.pa) { position: absolute; inset: 0; }
  .pv-art { position: absolute; inset: 8% 8% 14%; width: 84%; height: 78%; object-fit: contain; filter: drop-shadow(0 12px 30px rgba(0, 0, 0, 0.6)); }
  .pv-note { position: absolute; right: 12px; bottom: 12px; text-shadow: 0 1px 4px #000; font-size: 0.72rem; color: rgba(255, 255, 255, 0.55); }
  .kind { font-family: var(--f-head); font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  h1 { margin: 4px 0 8px; font-size: 1.7rem; font-weight: 700; line-height: 1.15; }
  .badges { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
  .b { display: inline-flex; align-items: center; height: 20px; padding: 0 7px; border-radius: var(--r-xs); font-family: var(--f-head); font-size: 0.7rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; background: var(--control-active); color: var(--text); }
  .b-sale { background: var(--primary); color: var(--on-primary); }
  .b-new { background: var(--ok); color: var(--ink-0); }
  .b-owned { background: color-mix(in srgb, var(--ok) 22%, var(--bg-raised)); color: var(--ok); }
  .b-limited { background: color-mix(in srgb, var(--warn) 25%, var(--bg-raised)); color: var(--warn); }
  .pricebox { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; padding: 14px 16px; border-radius: var(--r-s); background: var(--surface); }
  .sale { display: grid; gap: 1px; font-size: 0.84rem; color: var(--text-2); }
  .sale b { color: var(--accent); font-weight: 600; }
  .sale span, .lim { display: inline-flex; align-items: center; gap: 5px; }
  .lim { font-size: 0.84rem; color: var(--warn); }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 16px 0 6px; }
  .owned { display: inline-flex; align-items: center; gap: 8px; height: 40px; padding: 0 14px; border-radius: var(--r-s); background: color-mix(in srgb, var(--ok) 14%, var(--surface)); color: var(--ok); font-weight: 600; }
  .heart { width: 40px; height: 40px; }
  .heart.on { color: var(--accent); }
  .heart.on :global(.hi) { fill: currentColor; }
  .why { display: flex; align-items: center; gap: 8px; margin: 4px 0 0; font-size: 0.88rem; color: var(--text-2); }
  .why :global(svg) { color: var(--warn); flex: none; }
  .facts { display: grid; gap: 8px; margin: 18px 0; }
  .facts div { display: grid; grid-template-columns: 96px 1fr; gap: 12px; font-size: 0.9rem; }
  dt { font-family: var(--f-head); font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); padding-top: 2px; }
  dd { margin: 0; color: var(--text-2); }
  .tooltip { display: grid; gap: 2px; max-width: 360px; padding: 10px 12px; border-radius: var(--r-s); border: 1px solid var(--line-2); background: color-mix(in srgb, var(--ink-0) 85%, var(--surface)); font-size: 0.86rem; color: #e8e8e8; }
  .tooltip b { font-family: var(--f-head); }
  .lh { margin: 20px 0 8px; }
  .lines { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
  .lines li { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: var(--r-xs); background: var(--surface); }
  .lines li.own { opacity: 0.75; }
  .li-icon { width: 30px; height: 30px; border-radius: 4px; overflow: hidden; flex: none; box-shadow: 0 0 0 1px currentColor; }
  .li-icon img { width: 100%; height: 100%; }
  .ln { flex: 1; min-width: 0; font-weight: 600; font-size: 0.9rem; }
  .lo { font-size: 0.8rem; color: var(--ok); }
  .lines :global(.q-epic) { color: #c58aff; }
  .lp { font-size: 0.8rem; color: var(--text-3); }
  .empty { border-radius: var(--r-s); background: var(--surface); }
  @container page (max-width: 860px) { .cols { grid-template-columns: 1fr; } .preview { height: 300px; } }
</style>
