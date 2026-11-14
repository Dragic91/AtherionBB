<script lang="ts">
  // Product card (spec §13.1, P20 redesign): large picture (render / mount render / framed icon over the category
  // painting), category eyebrow in the category colour, name in item-quality colour with a rarity accent line, big
  // price with sale strikethrough and the real end time, badges (NEW, SALE −x %, LIMITED, OWNED), wishlist heart,
  // add to cart, optional compare toggle. The whole card is one link (the name's ::after) for pointer users.
  import Coin from './Coin.svelte';
  import OfferArt from './OfferArt.svelte';
  import SIcon from './SIcon.svelte';
  import { addToCart, clock, KIND, left, shop, tick, toggleWish, type Offer, type ShopArt } from './shop.svelte.ts';

  let { offer, art = null, compare = undefined, oncompare = undefined, wide = false }: { offer: Offer; art?: ShopArt | null; compare?: boolean; oncompare?: (o: Offer) => void; wide?: boolean } = $props();
  let wished = $state<boolean | null>(null);
  const isWished = $derived(wished ?? offer.wishlisted ?? shop.wish.has(offer.sku));
  const href = $derived(`/shop/item/?sku=${encodeURIComponent(offer.sku)}`);
  const price = $derived(offer.finalPriceDp);
  const was = $derived(offer.salePriceDp !== null || offer.bundlePriceDp !== null ? offer.listPriceDp : null);
  $effect(() => { if (offer.saleEndsAt) tick(); });
</script>

<article class={`pcard q-border-${offer.quality}`} class:pcard--wide={wide} class:pcard--owned={offer.owned} data-cat={offer.category} data-sku={offer.sku} data-testid="product-card">
  <a class="pcard__art" href={href} tabindex="-1" aria-hidden="true"><OfferArt {offer} {art} size={wide ? 'hero' : 'card'} /></a>
  <div class="pcard__badges">
    {#if offer.owned}<span class="badge badge--owned"><SIcon name="check" size={12} />Owned</span>{/if}
    {#if offer.discountPct}<span class="badge badge--sale">Sale −{offer.discountPct}%</span>{/if}
    {#if offer.traits.new}<span class="badge badge--new">New</span>{/if}
    {#if offer.traits.limited && offer.availableTo}<span class="badge">Limited</span>{/if}
    {#if offer.bundlePriceDp !== null}<span class="badge badge--sale">You own {offer.ownedLines.length} of {offer.lineCount}</span>
    {:else if offer.kind === 'bundle' && offer.lineCount}<span class="badge badge--count">{offer.lineCount} items</span>{/if}
  </div>
  <button class="pcard__wish" type="button" aria-pressed={isWished} aria-label={`${isWished ? 'Remove' : 'Add'} ${offer.name} ${isWished ? 'from' : 'to'} your wishlist`} onclick={async () => { const r = await toggleWish({ ...offer, wishlisted: isWished }); if (r !== null) wished = r; }}>
    <SIcon name="heart" size={18} />
  </button>
  <div class="pcard__body">
    <p class="pcard__kind">{offer.categoryName ?? KIND[offer.kind]}</p>
    <h3 class="pcard__name" title={offer.name}><a class={`q-${offer.quality}`} href={href}>{offer.name}</a></h3>
    {#if offer.saleEndsAt}<p class="pcard__ends"><SIcon name="clock" size={13} /><span>Ends in {left(offer.saleEndsAt, clock.now)}</span></p>
    {:else if offer.availableTo}<p class="pcard__ends"><SIcon name="clock" size={13} /><span>Available for {left(offer.availableTo, clock.now)}</span></p>{/if}
    <div class="pcard__foot">
      <div class="pcard__price">
        {#if price !== null}<Coin amount={price} {art} />{#if was !== null && was !== price}<Coin amount={was} {art} strike />{/if}
        {:else if offer.priceVp !== null}<Coin amount={offer.priceVp} cur="VP" {art} />{/if}
      </div>
      {#if offer.owned}<span class="pcard__owned"><SIcon name="check" size={14} />Owned</span>
      {:else if offer.purchasable}<button class="pcard__add" type="button" aria-label={`Add ${offer.name} to your cart`} onclick={() => addToCart(offer)}><SIcon name="cart" size={18} /><span aria-hidden="true">Add</span></button>{/if}
    </div>
    {#if compare !== undefined}
      <label class="pcard__cmp"><input type="checkbox" checked={compare} onchange={() => oncompare?.(offer)} /><span>Compare</span></label>
    {/if}
  </div>
</article>
