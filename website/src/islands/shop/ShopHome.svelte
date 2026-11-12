<script lang="ts">
  // Shop home (spec §13.3): featured banner rotation (offers flagged featured), current sales with their real end times,
  // categories, new arrivals, bundles, and the Donation Points call-out. Rotation pauses on hover/focus and never runs
  // with reduced motion.
  import { onMount } from 'svelte';
  import { request } from '../api.ts';
  import Coin from './Coin.svelte';
  import ProductCard from './ProductCard.svelte';
  import SIcon from './SIcon.svelte';
  import { addToCart, apiErr, bannerFor, boot, catUrl, clock, iconUrl, left, shop, tick, type Catalog, type Offer, type ShopArt } from './shop.svelte.ts';

  let { art = null }: { art?: ShopArt | null } = $props();
  let all = $state<Catalog | null>(null);
  let error = $state('');
  let slide = $state(0);
  let paused = $state(false);
  const featured = $derived((all?.offers ?? []).filter((o) => o.traits.featured).slice(0, 5));
  const sales = $derived((all?.offers ?? []).filter((o) => o.salePriceDp !== null).sort((a, b) => (b.discountPct ?? 0) - (a.discountPct ?? 0)).slice(0, 8));
  const fresh = $derived((all?.offers ?? []).filter((o) => o.traits.new).slice(0, 8));
  const bundles = $derived((all?.offers ?? []).filter((o) => o.kind === 'bundle').slice(0, 4));
  const tops = $derived((all?.categories ?? []).filter((c) => !c.parent && c.count > 0));

  onMount(() => {
    tick();
    (async () => {
      await boot();
      if (shop.config && !shop.config.enabled) { error = 'The shop is not open on this realm yet.'; return; }
      try { all = await request<Catalog>('GET', '/shop/catalog?pageSize=60&sort=featured'); } catch (e) { error = apiErr(e); }
    })();
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const id = setInterval(() => { if (!reduce && !paused && featured.length > 1 && document.visibilityState === 'visible') slide = (slide + 1) % featured.length; }, 7000);
    return () => clearInterval(id);
  });
  const price = (o: Offer) => o.finalPriceDp ?? o.priceDp ?? 0;
</script>

{#if error}<div class="notice notice--warn" role="status"><p>{error}</p></div>{/if}

{#if featured.length}
  <section class="feat" aria-roledescription="carousel" aria-label="Featured" onmouseenter={() => (paused = true)} onmouseleave={() => (paused = false)} onfocusin={() => (paused = true)} onfocusout={() => (paused = false)} data-testid="featured">
    {#each featured as o, i (o.sku)}
      {@const banner = bannerFor(art, o.name)}
      {@const icon = iconUrl(art, o.icon)}
      <div class="feat__slide" data-on={i === slide ? '' : undefined} aria-hidden={i !== slide} role="group" aria-roledescription="slide" aria-label={`${i + 1} of ${featured.length}: ${o.name}`}>
        {#if banner}<img class="feat__img" src={banner} alt="" loading={i === 0 ? 'eager' : 'lazy'} />{:else if icon}<span class={`pcard__icon feat__icon q-border-${o.quality}`}><img src={icon} alt="" width="56" height="56" /></span>{/if}
        <p class="eyebrow">{o.categoryName ?? 'Featured'}{o.traits.limited && o.availableTo ? ' · limited' : ''}</p>
        <h2 class="feat__title">{o.name}</h2>
        <div class="pbuy__price">
          <Coin amount={price(o)} {art} big />{#if o.salePriceDp !== null && o.listPriceDp !== null}<Coin amount={o.listPriceDp} {art} strike />{/if}
          {#if o.saleEndsAt}<span class="pcard__ends"><SIcon name="clock" size={14} />Sale ends in {left(o.saleEndsAt, clock.now)}</span>{/if}
          {#if o.availableTo}<span class="pcard__ends"><SIcon name="clock" size={14} />Available for {left(o.availableTo, clock.now)}</span>{/if}
        </div>
        <div class="btn-row">
          <a class="btn btn--primary" href={`/shop/item/?sku=${encodeURIComponent(o.sku)}`} tabindex={i === slide ? 0 : -1}>View</a>
          {#if o.purchasable}<button class="btn btn--secondary" type="button" tabindex={i === slide ? 0 : -1} onclick={() => addToCart(o)}>Add to cart</button>{/if}
        </div>
      </div>
    {/each}
    {#if featured.length > 1}
      <div class="feat__dots">
        {#each featured as o, i (o.sku)}<button type="button" aria-label={`Show ${o.name}`} aria-current={i === slide} onclick={() => (slide = i)}></button>{/each}
      </div>
    {/if}
  </section>
{:else if !error}
  <div class="feat" aria-busy="true"><div class="feat__slide" data-on><p class="eyebrow">Bronzebeard Shop</p><p class="feat__title">Cosmetics, convenience and services</p></div></div>
{/if}

{#if sales.length}
  <section class="srow" aria-labelledby="h-sales">
    <div class="sec-head"><div><p class="eyebrow">Deals</p><h2 id="h-sales">On sale now</h2></div><a class="sec-head__more" href="/shop/browse/?sale=1&sort=discount">All deals <SIcon name="arrow" size={16} /></a></div>
    <div class="hscroll">{#each sales as o (o.sku)}<ProductCard offer={o} {art} />{/each}</div>
  </section>
{/if}

{#if tops.length}
  <section class="srow" aria-labelledby="h-cats">
    <div class="sec-head"><div><p class="eyebrow">Browse</p><h2 id="h-cats">Categories</h2></div></div>
    <div class="ctiles">
      {#each tops as c (c.slug)}
        {@const ci = catUrl(art, c.icon)}
        <a class="ctile" href={`/shop/browse/?cat=${c.slug}`}>{#if ci}<img src={ci} alt="" width="40" height="40" />{:else}<span class="ctile__g"><SIcon name="grid" /></span>{/if}<span>{c.name}<small>{c.count} offers</small></span></a>
      {/each}
    </div>
  </section>
{/if}

{#if fresh.length}
  <section class="srow" aria-labelledby="h-new">
    <div class="sec-head"><div><p class="eyebrow">Just added</p><h2 id="h-new">New in the shop</h2></div><a class="sec-head__more" href="/shop/browse/?new=1">Everything new <SIcon name="arrow" size={16} /></a></div>
    <div class="hscroll">{#each fresh as o (o.sku)}<ProductCard offer={o} {art} />{/each}</div>
  </section>
{/if}

{#if bundles.length}
  <section class="srow" aria-labelledby="h-bundles">
    <div class="sec-head"><div><p class="eyebrow">Better together</p><h2 id="h-bundles">Bundles</h2></div><a class="sec-head__more" href="/shop/browse/?cat=bundles">All bundles <SIcon name="arrow" size={16} /></a></div>
    <p class="muted">A bundle costs less for every item you already own: owned items are taken off the price and never delivered twice.</p>
    <div class="pgrid">{#each bundles as o (o.sku)}<ProductCard offer={o} {art} wide />{/each}</div>
  </section>
{/if}

<section class="srow" aria-labelledby="h-dp">
  <div class="pbuy">
    <div><p class="eyebrow">Donation Points</p><h2 id="h-dp">One balance for the shop, the launcher and the game</h2></div>
    <p class="muted">1 DP = 1 USD, with the bonus tiers Ascension used. Donation Points never expire. Everything here is cosmetic, convenience or a character service: nothing sold for DP makes a character stronger.</p>
    <div class="btn-row"><a class="btn btn--primary" href="/shop/points/">Get Donation Points</a><a class="btn btn--tertiary" href="/shop/orders/">Your orders</a></div>
  </div>
</section>
