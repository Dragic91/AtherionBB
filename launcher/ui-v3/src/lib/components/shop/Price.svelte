<script lang="ts">
  import { num, t } from "$lib/i18n";
  // DP price with the client's own DP coin (shop-dp, D-032; a CSS coin when the art cache is empty), the list price
  // struck through during a sale, and a screen-reader sentence (spec §13.5 #17).
  import { artFallback, shopDp } from "$lib/art";
  let { dp, list = null, vp = null, size = "md" }: { dp: number | null | undefined; list?: number | null; vp?: number | null; size?: "sm" | "md" | "lg" } = $props();
  const onSale = $derived(list != null && dp != null && list > dp);
  const sr = $derived(dp == null ? t("shopLocked.power") : onSale ? t("price.dpSrSale", { n: dp, was: list ?? 0 }) : t("price.dpSr", { n: dp }));
</script>

<span class="price {size}">
  <span class="sr-only">{sr}</span>
  {#if dp != null}
    <span class="coin" aria-hidden="true"><img src={shopDp()} use:artFallback alt="" /></span>
    <span class="now num" aria-hidden="true">{num(dp)}</span>
    {#if onSale}<s class="was num" aria-hidden="true">{num(list ?? 0)}</s>{/if}
    <span class="unit" aria-hidden="true">DP</span>
  {:else if vp != null}
    <span class="now num" aria-hidden="true">{num(vp)}</span><span class="unit" aria-hidden="true">LP</span>
  {:else}
    <span class="na" aria-hidden="true">—</span>
  {/if}
</span>

<style>
  .price { display: inline-flex; align-items: center; gap: 5px; font-family: var(--f-head); font-weight: 700; color: var(--text); white-space: nowrap; }
  .coin { position: relative; display: inline-block; width: 18px; height: 18px; border-radius: 50%; background: radial-gradient(circle at 35% 30%, #ffe08a, #e0a526 60%, #9c6a10); flex: none; overflow: hidden; }
  .coin img { position: absolute; inset: -2px; width: calc(100% + 4px); height: calc(100% + 4px); }
  .now { font-size: 1rem; }
  .was { color: var(--text-3); font-weight: 600; font-size: 0.82rem; text-decoration-thickness: 1.5px; }
  .unit { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.04em; color: var(--text-2); }
  .na { color: var(--text-3); }
  .sm .coin { width: 15px; height: 15px; }
  .sm .now { font-size: 0.9rem; }
  .lg .coin { width: 26px; height: 26px; }
  .lg .now { font-size: 1.6rem; }
  .lg .was { font-size: 1rem; }
  .lg .unit { font-size: 0.86rem; }
</style>
