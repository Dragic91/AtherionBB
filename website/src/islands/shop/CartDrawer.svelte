<script lang="ts">
  // Mini-cart drawer (spec §13.5 #7, P20 redesign): slides in from the right when something is added to the cart or the
  // cart button is pressed. Lines priced by bb-api (catalog?skus=…; offers already on the page are reused), the line
  // just added is highlighted, subtotal and balance after, then the full cart page for character, gift and checkout.
  // A modal <dialog>: Esc and the backdrop close it, focus returns to where it was.
  import { tick as nextTick } from 'svelte';
  import { request } from '../api.ts';
  import Coin from './Coin.svelte';
  import OfferArt from './OfferArt.svelte';
  import SIcon from './SIcon.svelte';
  import { KIND, removeFromCart, shop, type Catalog, type ShopArt } from './shop.svelte.ts';

  let { art = null }: { art?: ShopArt | null } = $props();
  let dlg: HTMLDialogElement | undefined = $state();
  let loading = $state(false);

  $effect(() => {
    if (!shop.drawer || !dlg || dlg.open) return;
    dlg.showModal();
    const missing = [...new Set(shop.cart)].filter((s) => !shop.known[s]);
    if (missing.length) {
      loading = true;
      request<Catalog>('GET', `/shop/catalog?pageSize=60&skus=${encodeURIComponent(missing.join(','))}`)
        .then((c) => { for (const o of c.offers) shop.known[o.sku] = o; })
        .catch(() => {})
        .finally(() => (loading = false));
    }
    nextTick().then(() => dlg?.querySelector<HTMLElement>('.cdrawer__go')?.focus());
  });
  const lines = $derived(shop.cart.map((sku, i) => ({ i, sku, o: shop.known[sku] })).filter((l) => l.o));
  const total = $derived(lines.reduce((a, l) => a + (l.o.finalPriceDp ?? 0), 0));
  const after = $derived(shop.wallet ? shop.wallet.dp - total : null);
  const close = () => dlg?.close();
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<dialog class="cdrawer" bind:this={dlg} onclose={() => { shop.drawer = false; shop.added = ''; }} onclick={(e) => { if (e.target === dlg) close(); }} aria-labelledby="cd-h">
  <div class="cdrawer__head">
    <h2 id="cd-h">Your cart <span>{shop.cart.length} {shop.cart.length === 1 ? 'item' : 'items'}</span></h2>
    <button class="iconbtn" type="button" aria-label="Close the cart" onclick={close}><SIcon name="x" /></button>
  </div>
  {#if shop.cart.length === 0}
    <div class="cdrawer__empty"><SIcon name="cart" size={40} stroke={1.4} /><p>Your cart is empty.</p><a class="btn btn--secondary" href="/shop/browse/">Browse the shop</a></div>
  {:else}
    <ul class="cdrawer__lines" aria-busy={loading}>
      {#each lines as l (l.i)}
        <li class:added={l.sku === shop.added}>
          <a class="cdrawer__thumb" href={`/shop/item/?sku=${encodeURIComponent(l.sku)}`} tabindex="-1" aria-hidden="true"><OfferArt offer={l.o} {art} size="thumb" /></a>
          <span class="cdrawer__name"><a class={`q-${l.o.quality}`} href={`/shop/item/?sku=${encodeURIComponent(l.sku)}`}>{l.o.name}</a><small>{l.sku === shop.added ? 'Just added · ' : ''}{KIND[l.o.kind]}</small></span>
          <span class="cdrawer__price">{#if l.o.finalPriceDp !== null}<Coin amount={l.o.finalPriceDp} {art} />{/if}</span>
          <button class="iconbtn" type="button" aria-label={`Remove ${l.o.name}`} onclick={() => removeFromCart(l.sku)}><SIcon name="trash" size={16} /></button>
        </li>
      {/each}
    </ul>
    <div class="cdrawer__foot">
      <dl><dt>Subtotal</dt><dd><Coin amount={total} {art} big /></dd>{#if after !== null}<dt>Balance after</dt><dd class:low={after < 0}>{after} DP</dd>{/if}</dl>
      <a class="btn btn--primary cdrawer__go" href="/shop/cart/">Go to checkout</a>
      <button class="btn btn--ghost" type="button" onclick={close}>Keep shopping</button>
      <p class="meta">Pick the character and gift options on the next step.</p>
    </div>
  {/if}
</dialog>
