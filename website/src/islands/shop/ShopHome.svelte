<script lang="ts">
  // Shop home rows (spec §13.3, P20 redesign; the featured carousel is ShopHero above the shop bar): category tiles with
  // the category cutout renders, current sales with their real end times, bundles, new arrivals and the Donation Points
  // band. Shares the catalog request with ShopHero (catalog() in shop.svelte.ts).
  import { onMount } from 'svelte';
  import Coin from './Coin.svelte';
  import ProductCard from './ProductCard.svelte';
  import SIcon from './SIcon.svelte';
  import { apiErr, boot, catalog, GLYPH, shop, sideUrl, tick, type Catalog, type ShopArt } from './shop.svelte.ts';

  let { art = null }: { art?: ShopArt | null } = $props();
  let all = $state<Catalog | null>(null);
  let error = $state('');
  const sales = $derived((all?.offers ?? []).filter((o) => o.salePriceDp !== null).sort((a, b) => (b.discountPct ?? 0) - (a.discountPct ?? 0)).slice(0, 8));
  const fresh = $derived((all?.offers ?? []).filter((o) => o.traits.new).slice(0, 8));
  const bundles = $derived((all?.offers ?? []).filter((o) => o.kind === 'bundle').slice(0, 2));
  const tops = $derived((all?.categories ?? []).filter((c) => !c.parent && c.count > 0));

  onMount(() => {
    tick();
    const list = catalog('pageSize=60&sort=featured'); // shared with ShopHero, started before the boot finishes
    list.catch(() => {});
    (async () => {
      await boot();
      if (shop.config && !shop.config.enabled) return; // the hero says so
      try { all = await list; } catch (e) { error = apiErr(e); }
    })();
  });
</script>

{#if error}<div class="notice notice--warn" role="status"><p>{error}</p></div>{/if}

<section class="srow srow--first" aria-labelledby="h-cats">
  <div class="sec-head"><div><p class="eyebrow">Browse</p><h2 id="h-cats">Shop by category</h2></div><a class="sec-head__more" href="/shop/browse/">Everything <SIcon name="arrow" size={16} /></a></div>
  <div class="ctiles" aria-busy={!all}>
    {#each tops as c (c.slug)}
      {@const side = sideUrl(art, c.slug)}
      <a class="ctile" data-cat={c.slug} href={`/shop/browse/?cat=${c.slug}`}>
        {#if side}<img class="ctile__img" src={side} alt="" loading="lazy" decoding="async" />{:else}<span class="ctile__g" aria-hidden="true"><SIcon name={GLYPH[c.slug] ?? 'star'} size={64} stroke={1.2} /></span>{/if}
        <span class="ctile__text">{c.name}<small>{c.count} offers</small></span>
      </a>
    {:else}
      {#each { length: 8 } as _}<span class="ctile ctile--ghost" aria-hidden="true"></span>{/each}
    {/each}
  </div>
</section>

{#if sales.length}
  <section class="srow" aria-labelledby="h-sales">
    <div class="sec-head"><div><p class="eyebrow">Deals</p><h2 id="h-sales">On sale now</h2></div><a class="sec-head__more" href="/shop/browse/?sale=1&sort=discount">All deals <SIcon name="arrow" size={16} /></a></div>
    <div class="hscroll">{#each sales as o (o.sku)}<ProductCard offer={o} {art} />{/each}</div>
  </section>
{/if}

{#if bundles.length}
  <section class="srow" aria-labelledby="h-bundles">
    <div class="sec-head"><div><p class="eyebrow">Better together</p><h2 id="h-bundles">Bundles</h2></div><a class="sec-head__more" href="/shop/browse/?cat=bundles">All bundles <SIcon name="arrow" size={16} /></a></div>
    <div class="bgrid">
      {#each bundles as o (o.sku)}<ProductCard offer={o} {art} wide />{/each}
      <aside class="bnote">
        {#if sideUrl(art, 'bundles')}<img class="bnote__img" src={sideUrl(art, 'bundles')} alt="" loading="lazy" decoding="async" />{:else}<SIcon name="package" size={28} stroke={1.6} />{/if}
        <h3>Pay only for what you are missing</h3>
        <p>A bundle costs less for every item you already own: owned items are taken off the price and never delivered twice.</p>
      </aside>
    </div>
  </section>
{/if}

{#if fresh.length}
  <section class="srow" aria-labelledby="h-new">
    <div class="sec-head"><div><p class="eyebrow">Just added</p><h2 id="h-new">New in the shop</h2></div><a class="sec-head__more" href="/shop/browse/?new=1">Everything new <SIcon name="arrow" size={16} /></a></div>
    <div class="hscroll">{#each fresh as o (o.sku)}<ProductCard offer={o} {art} />{/each}</div>
  </section>
{/if}

<section class="srow" aria-labelledby="h-dp">
  <div class="dpband">
    <div class="dpband__coin" aria-hidden="true">{#if art?.dp}<img src={`${art.base}shop-dp.webp`} alt="" width="96" height="96" loading="lazy" />{:else}<span class="coin__disc">DP</span>{/if}</div>
    <div class="dpband__copy">
      <p class="eyebrow">Donation Points</p>
      <h2 id="h-dp">One balance for the shop, the launcher and the game</h2>
      <p>1 DP = 1 USD, with the bonus tiers Ascension used. Donation Points never expire. Everything here is cosmetic, convenience or a character service: nothing sold for DP makes a character stronger.</p>
    </div>
    <div class="dpband__cta">
      {#if shop.wallet}<p class="dpband__bal">Your balance <Coin amount={shop.wallet.dp} {art} big /></p>{/if}
      <div class="btn-row"><a class="btn btn--primary" href="/shop/points/">Get Donation Points</a><a class="btn btn--ghost" href="/shop/orders/">Your orders</a></div>
    </div>
  </div>
</section>
