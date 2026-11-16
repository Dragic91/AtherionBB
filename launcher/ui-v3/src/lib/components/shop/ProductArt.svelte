<script lang="ts">
  // Large product art for cards, the detail page and the featured banner (Battle.net shop look: no lonely icon in an empty
  // box). Layers, best first, each hiding itself when its file is missing (art.ts artFallback):
  //   1. the offer's own render (assets-private/shop-renders/<sku>/{card,hero}.webp; launcher-art sub-feed, D-036), else a
  //      captured store render of the same mount;
  //   2. the store's category render (transparent "sidebar" art) on the category tint;
  //   3. without any web art: the category's client key art (loading screen / zone painting, D-032) with the item icon large.
  // The item icon always sits in a corner chip in the item-quality colour, and a rarity bar runs along the bottom.
  import { artFallback, shopIcon, shopKeyArt, shopPromo, shopRender, shopSide } from "$lib/art";
  import type { ShopCategory, ShopOffer } from "$lib/engine";
  import { qClass } from "./quality";

  let { offer, category, size = "card", parentSlug = null }: { offer: ShopOffer; category?: ShopCategory; size?: "card" | "hero" | "thumb"; parentSlug?: string | null } = $props();
  const slug = $derived(category?.slug ?? offer.categorySlug ?? "");
  const parent = $derived(parentSlug ?? (category as (ShopCategory & { parentSlug?: string | null }) | undefined)?.parentSlug ?? null);
  const group = $derived(TINT[slug] ?? TINT[parent ?? ""] ?? "gold");
  let renderOk = $state(false);
  let sideOk = $state(false);
  const promo = $derived(shopPromo(offer.name));
</script>

<script lang="ts" module>
  // category → tint group (colours in the style block; one hue per family, all on the charcoal base)
  const TINT: Record<string, string> = {
    mounts: "frost", pets: "fel", toys: "arcane", appearances: "blood", weapons: "blood", armor: "blood", convenience: "gold",
    services: "sky", guild: "sky", bundles: "ember", "bazaar-tokens": "gold",
    "character-services": "sky", "guild-services": "sky", "spell-visuals": "arcane", "misc-appearances": "blood", "scrolls-and-tomes": "gold",
  };
</script>

<div class="pa {size} t-{group} {qClass(offer.quality)}" class:has-render={renderOk} class:has-side={sideOk} aria-hidden="true">
  <img class="key" src={shopKeyArt(slug, parent)} use:artFallback alt="" loading="lazy" />
  <span class="tint"></span>
  <img class="side" src={shopSide(slug, parent)} use:artFallback alt="" loading="lazy" onload={() => (sideOk = true)} />
  {#if size !== "thumb"}
    <img class="render" src={shopRender(offer.sku, size === "hero" ? "hero" : "card")} use:artFallback={promo ?? undefined} alt="" loading="lazy" onload={() => (renderOk = true)} />
  {/if}
  <!-- no item icon (bundles): no "?" chip over the art -->
  {#if offer.icon}
    <span class="pa-big"><img src={shopIcon(offer.icon)} use:artFallback alt="" loading="lazy" /></span>
    <span class="pa-chip"><img src={shopIcon(offer.icon)} use:artFallback alt="" loading="lazy" /></span>
  {/if}
  <span class="bar"></span>
</div>

<style>
  .pa { position: relative; overflow: hidden; isolation: isolate; background: var(--bg-raised); --tint: #3a2a16; --tint-2: #8a5a1c; }
  .t-frost { --tint: #14303f; --tint-2: #3f8fb5; }
  .t-fel { --tint: #1d3318; --tint-2: #5f9a3a; }
  .t-arcane { --tint: #2c1a3d; --tint-2: #8a55c4; }
  .t-blood { --tint: #3b1619; --tint-2: #b0473d; }
  .t-gold { --tint: #3a2c10; --tint-2: #c99a2e; }
  .t-sky { --tint: #15283d; --tint-2: #4a7fc0; }
  .t-ember { --tint: #3d2010; --tint-2: #e8731c; }
  .key { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: saturate(0.85) brightness(0.55); transform: scale(1.06); }
  .tint { position: absolute; inset: 0; background: radial-gradient(90% 90% at 70% 65%, color-mix(in srgb, var(--tint-2) 45%, transparent), transparent 70%), linear-gradient(180deg, color-mix(in srgb, var(--tint) 55%, transparent), color-mix(in srgb, var(--tint) 92%, black)); }
  .side { position: absolute; right: 4%; bottom: 6%; height: 86%; width: 72%; object-fit: contain; object-position: right bottom; filter: drop-shadow(0 10px 18px rgba(0, 0, 0, 0.6)); transition: transform var(--t) var(--ease); }
  .render { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .has-render .side, .has-render .key { visibility: hidden; }
  /* without web art: the item icon large on the key art */
  .pa-big { position: absolute; left: 50%; top: 46%; width: 76px; height: 76px; transform: translate(-50%, -50%); border-radius: 10px; overflow: hidden; box-shadow: 0 0 0 2px currentColor, 0 0 30px color-mix(in srgb, currentColor 45%, transparent), 0 12px 30px rgba(0, 0, 0, 0.7); }
  .pa-big img, .pa-chip img { width: 100%; height: 100%; }
  .has-side .pa-big, .has-render .pa-big { display: none; }
  .pa-chip { position: absolute; left: 10px; bottom: 12px; width: 36px; height: 36px; border-radius: 6px; overflow: hidden; box-shadow: 0 0 0 2px currentColor, 0 4px 12px rgba(0, 0, 0, 0.6); }
  .pa:not(.has-side):not(.has-render) .pa-chip { display: none; }
  .bar { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: currentColor; box-shadow: 0 -6px 18px color-mix(in srgb, currentColor 55%, transparent); }
  .q-common .bar, .q-poor .bar { opacity: 0.35; }
  /* sizes */
  .card { height: 168px; }
  .hero { height: 100%; min-height: 360px; }
  .hero .pa-big { width: 128px; height: 128px; }
  .hero .pa-chip { width: 56px; height: 56px; left: 18px; bottom: 18px; border-radius: 8px; }
  .hero .side { height: 88%; width: 80%; right: 6%; }
  .thumb { width: 64px; height: 48px; border-radius: 4px; }
  .thumb .pa-chip { width: 22px; height: 22px; left: 4px; bottom: 5px; border-radius: 3px; }
  .thumb .pa-big { width: 30px; height: 30px; }
  .thumb .bar { height: 2px; }
  :global(.card:hover) .side { transform: scale(1.04) translateY(-2px); }
</style>
