<script lang="ts">
  // Product card (spec §13.1): art, name in item-quality colour, kind + category, price with sale strikethrough and the
  // real end time, badges (NEW, SALE −x %, LIMITED, OWNED), wishlist heart, add to cart, optional compare toggle.
  import Coin from './Coin.svelte';
  import SIcon from './SIcon.svelte';
  import { addToCart, bannerFor, clock, iconUrl, KIND, left, shop, tick, toggleWish, type Offer, type ShopArt } from './shop.svelte.ts';

  let { offer, art = null, compare = undefined, oncompare = undefined, wide = false }: { offer: Offer; art?: ShopArt | null; compare?: boolean; oncompare?: (o: Offer) => void; wide?: boolean } = $props();
  let wished = $state<boolean | null>(null);
  const isWished = $derived(wished ?? offer.wishlisted ?? shop.wish.has(offer.sku));
  const icon = $derived(iconUrl(art, offer.icon));
  const banner = $derived(wide ? bannerFor(art, offer.name) : null);
  const href = $derived(`/shop/item/?sku=${encodeURIComponent(offer.sku)}`);
  const price = $derived(offer.finalPriceDp);
  const was = $derived(offer.salePriceDp !== null || offer.bundlePriceDp !== null ? offer.listPriceDp : null);
  $effect(() => { if (offer.saleEndsAt) tick(); });
  let broken = $state(false);
</script>

<article class="pcard" class:pcard--wide={wide} class:pcard--owned={offer.owned} data-sku={offer.sku} data-testid="product-card">
  <a class="pcard__art" href={href} tabindex="-1" aria-hidden="true">
    {#if banner}<img class="pcard__banner" src={banner} alt="" loading="lazy" />{/if}
    <span class={`pcard__icon q-border-${offer.quality}`}>
      {#if icon && !broken}<img src={icon} alt="" width="56" height="56" loading="lazy" onerror={() => (broken = true)} />{:else}<SIcon name={offer.kind === 'bundle' ? 'package' : offer.kind === 'service' ? 'shield' : 'star'} size={28} />{/if}
    </span>
  </a>
  <div class="pcard__badges">
    {#if offer.owned}<span class="badge badge--owned"><SIcon name="check" size={12} />Owned</span>{/if}
    {#if offer.discountPct}<span class="badge badge--sale">Sale −{offer.discountPct}%</span>{/if}
    {#if offer.traits.new}<span class="badge badge--new">New</span>{/if}
    {#if offer.traits.limited && offer.availableTo}<span class="badge">Limited</span>{/if}
    {#if offer.bundlePriceDp !== null}<span class="badge badge--sale">You own {offer.ownedLines.length} of {offer.lineCount}</span>{/if}
  </div>
  <button class="pcard__wish" type="button" aria-pressed={isWished} aria-label={`${isWished ? 'Remove' : 'Add'} ${offer.name} ${isWished ? 'from' : 'to'} your wishlist`} onclick={async () => { const r = await toggleWish({ ...offer, wishlisted: isWished }); if (r !== null) wished = r; }}>
    <SIcon name="heart" size={18} />
  </button>
  <div class="pcard__body">
    <h3 class="pcard__name"><a class={`q-${offer.quality}`} href={href}>{offer.name}</a></h3>
    <p class="pcard__meta">{offer.categoryName ?? KIND[offer.kind]}{offer.kind !== 'vanity' ? ` · ${KIND[offer.kind]}` : ''}</p>
    <div class="pcard__price">
      {#if price !== null}<Coin amount={price} {art} />{#if was !== null && was !== price}<Coin amount={was} {art} strike />{/if}
      {:else if offer.priceVp !== null}<Coin amount={offer.priceVp} cur="VP" {art} />{/if}
    </div>
    {#if offer.saleEndsAt}<p class="pcard__ends"><SIcon name="clock" size={13} /><span>Ends in {left(offer.saleEndsAt, clock.now)}</span></p>
    {:else if offer.availableTo}<p class="pcard__ends"><SIcon name="clock" size={13} /><span>Available for {left(offer.availableTo, clock.now)}</span></p>{/if}
  </div>
  <div class="pcard__actions">
    {#if offer.owned}<span class="pcard__owned">In your collection</span>
    {:else if offer.purchasable}<button class="btn btn--small btn--buy" type="button" onclick={() => addToCart(offer)}><SIcon name="cart" size={16} />Add to cart</button>{/if}
    {#if compare !== undefined}
      <label class="pcard__cmp"><input type="checkbox" checked={compare} onchange={() => oncompare?.(offer)} /><span>Compare</span></label>
    {/if}
  </div>
</article>
