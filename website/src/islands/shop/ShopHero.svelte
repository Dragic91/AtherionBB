<script lang="ts">
  // Shop home hero (spec §13.3 "featured banner rotation", P20 redesign): full-bleed key art under the nav, one slide per
  // offer flagged featured, with a product rail on wide screens (Battle.net shop layout). Art per slide: the offer's
  // render, a captured mount render or the bundle promo art, else its framed icon over the category painting. Rotation
  // every 7 s, paused on hover/focus, by the pause button, in a hidden tab and always with reduced motion.
  import { onMount } from 'svelte';
  import Coin from './Coin.svelte';
  import OfferArt from './OfferArt.svelte';
  import SIcon from './SIcon.svelte';
  import { addToCart, apiErr, boot, catalog, clock, KIND, left, shop, tick, type Offer, type ShopArt } from './shop.svelte.ts';

  let { art = null }: { art?: ShopArt | null } = $props();
  let offers = $state<Offer[] | null>(null);
  let error = $state('');
  let slide = $state(0);
  let hover = $state(false);
  let stopped = $state(false);
  let reduce = $state(false);
  const featured = $derived((offers ?? []).filter((o) => o.traits.featured).slice(0, 5));
  const running = $derived(!reduce && !stopped && !hover && featured.length > 1);

  onMount(() => {
    tick();
    reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    // the catalog request starts at once, in parallel with the session/config boot (shortest path to the hero)
    const list = catalog('pageSize=60&sort=featured');
    list.catch(() => {});
    (async () => {
      await boot();
      if (shop.config && !shop.config.enabled) { error = 'The shop is not open on this realm yet.'; return; }
      try { offers = (await list).offers; } catch (e) { error = apiErr(e); }
    })();
    const id = setInterval(() => { if (running && document.visibilityState === 'visible') slide = (slide + 1) % featured.length; }, 7000);
    return () => clearInterval(id);
  });
  const price = (o: Offer) => o.finalPriceDp ?? o.priceDp ?? 0;
  const href = (o: Offer) => `/shop/item/?sku=${encodeURIComponent(o.sku)}`;
</script>

<section class="shero" data-testid="featured" aria-roledescription="carousel" aria-label="Featured"
  onmouseenter={() => (hover = true)} onmouseleave={() => (hover = false)} onfocusin={() => (hover = true)} onfocusout={() => (hover = false)}>
  {#if featured.length}
    {#each featured as o, i (o.sku)}
      <div class="shero__slide" data-cat={o.category} data-on={i === slide ? '' : undefined} aria-hidden={i !== slide} role="group" aria-roledescription="slide" aria-label={`${i + 1} of ${featured.length}: ${o.name}`}>
        <div class="shero__art"><OfferArt offer={o} {art} size="hero" eager={i === 0} /></div>
        <div class="container shero__inner">
          <div class="shero__copy">
            <p class="shero__eyebrow"><span>Featured</span>{o.categoryName ?? KIND[o.kind]}{o.traits.limited && o.availableTo ? ' · Limited time' : ''}</p>
            <h2 class={`shero__title q-${o.quality}`}>{o.name}</h2>
            <p class="shero__sub">{KIND[o.kind]}{o.traits.accountUnlock ? ' · Account-wide: every character' : ''}{o.kind === 'bundle' ? ` · ${o.lineCount} items` : ''}{o.traits.giftable ? ' · Can be gifted' : ''}</p>
            <div class="shero__price">
              <Coin amount={price(o)} {art} big />{#if o.salePriceDp !== null && o.listPriceDp !== null}<Coin amount={o.listPriceDp} {art} strike />{/if}
              {#if o.discountPct}<span class="badge badge--sale">−{o.discountPct}%</span>{/if}
            </div>
            {#if o.saleEndsAt}<p class="shero__ends"><SIcon name="clock" size={15} />{o.saleLabel ?? 'Sale'} ends in {left(o.saleEndsAt, clock.now)}</p>
            {:else if o.availableTo}<p class="shero__ends"><SIcon name="clock" size={15} />Available for {left(o.availableTo, clock.now)}</p>{/if}
            <div class="btn-row">
              <a class="btn btn--primary" href={href(o)} tabindex={i === slide ? 0 : -1}>View offer</a>
              {#if o.owned}<span class="pcard__owned"><SIcon name="check" />In your collection</span>
              {:else if o.purchasable}<button class="btn btn--ghost" type="button" tabindex={i === slide ? 0 : -1} onclick={() => addToCart(o)}><SIcon name="cart" />Add to cart</button>{/if}
            </div>
          </div>
        </div>
      </div>
    {/each}
    <div class="container shero__rail-wrap">
      <ul class="shero__rail" aria-label="Featured offers">
        {#each featured as o, i (o.sku)}
          <li><button type="button" class="shero__tab" aria-current={i === slide} data-run={i === slide && running ? '' : undefined} onclick={() => (slide = i)}>
            <span class="shero__thumb"><OfferArt offer={o} {art} size="thumb" /></span>
            <span class="shero__tabtext"><span class={`q-${o.quality}`}>{o.name}</span><small>{o.categoryName ?? KIND[o.kind]}</small></span>
          </button></li>
        {/each}
      </ul>
      {#if featured.length > 1 && !reduce}
        <button type="button" class="shero__pause" aria-label={stopped ? 'Start the rotation' : 'Pause the rotation'} aria-pressed={stopped} onclick={() => (stopped = !stopped)}><SIcon name={stopped ? 'play' : 'pause'} size={14} /></button>
      {/if}
    </div>
  {:else}
    <div class="shero__slide shero__slide--empty" data-on>
      <div class="container shero__inner"><div class="shero__copy">
        <p class="shero__eyebrow"><span>Bronzebeard Shop</span></p>
        <p class="shero__title">{error || 'Cosmetics, convenience and character services for Bronzebeard'}</p>
        <p class="shero__sub">One Donation Points balance for the website, the launcher and the game.</p>
      </div></div>
    </div>
  {/if}
</section>
