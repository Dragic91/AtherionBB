<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  // Product card (spec §13.1, Battle.net shop look): large product art (ProductArt: the offer render, the store's category
  // render on the category tint, or client key art), the item icon as a quality-ringed chip, name in the item-quality colour, category, price with
  // the sale strikethrough + countdown, badges (NEW, SALE −x %, OWNED, LOCKED, LIMITED, GIFT, TEST) and the wishlist
  // heart. The card's main button opens the detail; the heart is its own button (no nested controls). The grid passes
  // `tabindex` for its roving focus (arrow keys / controller).
  import { app } from "$lib/app.svelte";
  import type { ShopCategory, ShopOffer } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import Icon from "../Icon.svelte";
  import Price from "./Price.svelte";
  import ProductArt from "./ProductArt.svelte";
  import { kindLabel, qClass } from "./quality";

  let { offer, category, tabindex = 0, onopen }: { offer: ShopOffer; category?: ShopCategory; tabindex?: number; onopen: () => void } = $props();
  const all = $derived(et.offerBadges(offer, { test: false, now: app.now }));
  // "gift" shows as a glyph in the meta line, so the art keeps at most two labels
  const badges = $derived(all.filter((b) => b.id !== "giftable").slice(0, 2));
  const giftable = $derived(all.some((b) => b.id === "giftable"));
  const left = $derived(offer.sale ? et.countdown(offer.sale.endsAt, app.now) : "");
  const wished = $derived(shop.wish.has(offer.sku));
  const label = $derived(
    [offer.name, category?.name, offer.priceDp != null ? t("price.dpSr", { n: offer.priceDp }) : "", ...all.map((b) => b.sr), left && left !== "ended" ? t("card.saleEnds", { t: left }) : ""].filter(Boolean).join(", "),
  );
</script>

<article class="card" class:owned={offer.owned} data-sku={offer.sku}>
  <button class="hit" {tabindex} aria-label={label} onclick={onopen} data-card></button>
  <div class="art">
    <ProductArt {offer} {category} size="card" />
    {#if badges.length}
      <span class="badges">
        {#each badges as b (b.id)}<span class="b b-{b.id}">{#if b.id === "owned"}<Icon name="check" size={11} stroke={3} />{:else if b.id === "locked"}<Icon name="lock" size={11} stroke={2.4} />{/if}{b.label}</span>{/each}
      </span>
    {/if}
  </div>
  <button class="heart" class:on={wished} aria-pressed={wished} aria-label={wished ? t("wish.removeNamed", { name: offer.name }) : t("wish.addNamed", { name: offer.name })} title={wished ? t("wish.on") : t("wish.add")} onclick={() => shop.toggleWish(offer)}>
    <Icon name="heart" size={16} stroke={2} class="hi" />
  </button>
  <div class="body" aria-hidden="true">
    <span class="name {qClass(offer.quality)}">{offer.name}</span>
    <span class="meta">{category?.name ?? kindLabel(offer.kind)}{offer.flags.includes("account_unlock") ? ` · ${t("card.allChars")}` : ""}{#if giftable}<span class="gi" title={t("badge.giftSr")}><Icon name="gift" size={12} /></span>{/if}</span>
    <span class="foot">
      <Price dp={offer.priceDp} list={offer.listPriceDp} vp={offer.priceVp} size="sm" />
      {#if left && left !== "ended"}<span class="left num" title={offer.sale?.label}><Icon name="timer" size={12} />{left}</span>{/if}
    </span>
  </div>
</article>

<style>
  .card { position: relative; display: flex; flex-direction: column; min-width: 0; border-radius: var(--r-s); background: var(--surface); overflow: hidden; transition: background var(--t-fast), transform var(--t) var(--ease), box-shadow var(--t-fast); }
  .card:hover { background: var(--surface-2); transform: translateY(-2px); box-shadow: var(--shadow-1); }
  .card:has(.hit:focus-visible) { box-shadow: 0 0 0 2px var(--accent); }
  .hit { position: absolute; inset: 0; z-index: 1; border: 0; background: none; padding: 0; border-radius: inherit; }
  .hit:focus-visible { outline: none; }
  .art { position: relative; }
  .owned .art { filter: saturate(0.6); }
  .badges { position: absolute; z-index: 1; left: 8px; top: 8px; display: flex; gap: 4px; flex-wrap: wrap; max-width: calc(100% - 52px); }
  .b { display: inline-flex; align-items: center; gap: 3px; height: 18px; padding: 0 6px; border-radius: var(--r-xs); font-family: var(--f-head); font-size: 0.66rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; background: var(--control-active); color: var(--text); }
  .b-sale { background: var(--primary); color: var(--on-primary); }
  .b-new { background: var(--ok); color: var(--ink-0); }
  .b-owned { background: color-mix(in srgb, var(--ok) 22%, var(--bg-raised)); color: var(--ok); }
  .b-locked { background: var(--control); color: var(--text-2); }
  .b-limited { background: color-mix(in srgb, var(--warn) 25%, var(--bg-raised)); color: var(--warn); }
  .heart { position: absolute; z-index: 2; top: 6px; right: 6px; display: grid; place-items: center; width: 30px; height: 30px; padding: 0; border: 0; border-radius: 50%; background: color-mix(in srgb, var(--scrim) 55%, transparent); color: var(--text-2); transition: color var(--t-fast), background var(--t-fast), transform var(--t-fast); }
  .heart:hover { color: #fff; background: color-mix(in srgb, var(--scrim) 80%, transparent); }
  .heart:active { transform: scale(0.92); }
  .heart.on { color: var(--accent); }
  .heart.on :global(.hi) { fill: currentColor; }
  .body { display: grid; gap: 3px; padding: 10px 12px 12px; min-width: 0; }
  .name { font-family: var(--f-head); font-weight: 700; font-size: 0.9rem; line-height: 1.25; min-height: 2.5em; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .meta { font-size: 0.78rem; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .gi { display: inline-flex; vertical-align: -2px; margin-left: 6px; color: var(--text-3); }
  .foot { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-top: 4px; }
  .left { display: inline-flex; align-items: center; gap: 3px; font-size: 0.74rem; font-weight: 600; color: var(--accent); }
  :global(.q-artifact) { color: #e6cc80; }
  :global(.q-heirloom) { color: #e6cc80; }
</style>
