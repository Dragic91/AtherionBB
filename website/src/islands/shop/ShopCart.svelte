<script lang="ts">
  // Cart (spec §13.5 #7): the live mini-cart idea without the realm step — lines priced by the API at view time,
  // per-order character picker ("deliver to"), optional gift with message, order summary with the balance after, one
  // Complete order button, then the confirmation with Undo for the cancel window (§8.5).
  import { onMount } from 'svelte';
  import { request } from '../api.ts';
  import { toast } from '../toast.ts';
  import Coin from './Coin.svelte';
  import OfferArt from './OfferArt.svelte';
  import SIcon from './SIcon.svelte';
  import { apiErr, boot, cancelOrder, clearCart, clock, KIND, left, loginHref, placeOrder, removeFromCart, shop, tick, type Catalog, type Offer, type Order, type ShopArt } from './shop.svelte.ts';

  interface Char { guid: number; name: string; level: number; race: string; class: string; online: boolean }
  let { art = null }: { art?: ShopArt | null } = $props();
  let offers = $state<Record<string, Offer>>({});
  let chars = $state<Char[]>([]);
  let target = $state('');
  let gift = $state(false);
  let giftTo = $state('');
  let giftMsg = $state('');
  let busy = $state(false);
  let error = $state('');
  let loaded = $state(false);
  let done = $state<Order | null>(null);

  async function price() {
    const skus = [...new Set(shop.cart)];
    if (!skus.length) { offers = {}; loaded = true; return; }
    try {
      const c = await request<Catalog>('GET', `/shop/catalog?pageSize=60&skus=${encodeURIComponent(skus.join(','))}`);
      offers = Object.fromEntries(c.offers.map((o) => [o.sku, o]));
      for (const s of skus) if (!offers[s]) removeFromCart(s, true); // no longer sold
    } catch (e) { error = apiErr(e); }
    loaded = true;
  }
  onMount(async () => {
    tick();
    await boot();
    await price();
    if (shop.session) { try { chars = await request<Char[]>('GET', '/account/characters'); } catch { /* none */ } }
  });
  const lines = $derived(shop.cart.map((sku, i) => ({ i, sku, o: offers[sku] })).filter((l) => l.o));
  const total = $derived(lines.reduce((a, l) => a + (l.o.finalPriceDp ?? 0), 0));
  const listTotal = $derived(lines.reduce((a, l) => a + (l.o.listPriceDp ?? l.o.finalPriceDp ?? 0), 0));
  const needsChar = $derived(lines.some((l) => l.o.kind === 'service'));
  const hasNonGift = $derived(lines.some((l) => !l.o.traits.giftable || l.o.kind === 'service'));
  const owned = $derived(lines.filter((l) => l.o.owned));
  const after = $derived(shop.wallet ? shop.wallet.dp - total : null);

  async function checkout() {
    error = '';
    if (!shop.session) { location.assign(loginHref()); return; }
    if (owned.length && !gift) { error = `${owned.map((l) => l.o.name).join(', ')} ${owned.length === 1 ? 'is' : 'are'} already in your collection: remove ${owned.length === 1 ? 'it' : 'them'} first.`; return; }
    if (needsChar && !target) { error = 'Pick the character for the character service.'; return; }
    if (gift && !giftTo.trim()) { error = 'Enter the name of the character who gets the gift.'; return; }
    busy = true;
    try {
      done = await placeOrder({
        lines: lines.map((l) => ({ sku: l.sku })),
        ...(target ? { target: { guid: Number(target) } } : {}),
        ...(gift ? { gift: { toCharacter: giftTo.trim(), message: giftMsg.trim() } } : {}),
      });
      clearCart();
    } catch (e) { error = apiErr(e); }
    finally { busy = false; }
  }
  async function undo() {
    if (!done) return;
    try { done = await cancelOrder(done.id); toast('success', 'Order cancelled. Your points are back.'); }
    catch (e) { toast('error', apiErr(e)); }
  }
</script>

{#if done}
  <section class="pbuy" aria-labelledby="done-h" data-testid="order-done">
    <h2 id="done-h">{done.state === 'cancelled' ? 'Order cancelled' : 'Thank you! Your order is on its way'}</h2>
    {#if done.state === 'cancelled'}<p>{done.totalDp} DP are back in your balance.</p>
    {:else}
      <p>Order <span class="mono">{done.id}</span> · {done.totalDp} DP{done.gift ? ` · gift to ${done.gift.toCharacter}` : ''}. Collection unlocks are added at once; items arrive in your bags, or by mail when the character is offline.</p>
      <ul class="lines">{#each done.lines as l (l.lineNo)}<li><span class={l.state === 'skipped_owned' ? 'owned' : ''}>{l.name}</span><span class="r st">{l.state === 'skipped_owned' ? 'Already owned' : 'Waiting for delivery'}</span></li>{/each}</ul>
    {/if}
    <div class="btn-row">
      {#if done.canCancel && done.cancelUntil && Date.parse(done.cancelUntil) > clock.now}<button class="btn btn--secondary" type="button" onclick={undo}>Undo ({left(done.cancelUntil, clock.now)})</button>{/if}
      <a class="btn btn--primary" href="/shop/orders/">Track your order</a><a class="btn btn--small" href="/shop/browse/">Keep shopping</a>
    </div>
  </section>
{:else if loaded && lines.length === 0}
  <div class="empty"><SIcon name="cart" size={44} stroke={1.3} /><h2>Your cart is empty</h2><p>Find something in the <a href="/shop/browse/">shop</a> or check your <a href="/shop/wishlist/">wishlist</a>.</p><a class="btn btn--primary" href="/shop/browse/">Browse the shop</a></div>
{:else}
  <div class="cartgrid">
    <section aria-labelledby="cart-h">
      <h2 id="cart-h" class="visually-hidden">Items</h2>
      <ul class="lines clines" data-testid="cart-lines">
        {#each lines as l (l.i)}
          <li class="cline">
            <a class="cline__art" href={`/shop/item/?sku=${encodeURIComponent(l.sku)}`} tabindex="-1" aria-hidden="true"><OfferArt offer={l.o} {art} size="thumb" /></a>
            <span class="cline__name"><small>{l.o.categoryName ?? KIND[l.o.kind]}</small><a class={`q-${l.o.quality}`} href={`/shop/item/?sku=${encodeURIComponent(l.sku)}`}>{l.o.name}</a><span class="meta">{KIND[l.o.kind]}{l.o.owned ? ' · already owned' : ''}{l.o.saleEndsAt ? ` · sale ends in ${left(l.o.saleEndsAt, clock.now)}` : ''}</span></span>
            <span class="r">{#if l.o.finalPriceDp !== null}<Coin amount={l.o.finalPriceDp} {art} />{/if}</span>
            <button class="iconbtn" type="button" aria-label={`Remove ${l.o.name}`} onclick={() => removeFromCart(l.sku)}><SIcon name="trash" /></button>
          </li>
        {/each}
      </ul>
      <div class="stack cartopts">
        {#if shop.session}
          <h3>Delivery</h3>
          <div class="field">
            <label for="c-char">{needsChar ? 'Character for the service' : gift ? 'Signed as (your character)' : 'Deliver items to'}</label>
            <select id="c-char" class="input" bind:value={target}>
              <option value="" disabled={needsChar}>{needsChar ? 'Pick a character' : 'My most recently played character'}</option>
              {#each chars as c (c.guid)}<option value={String(c.guid)}>{c.name} · {c.level} {c.race} {c.class}{c.online ? ' (online)' : ''}</option>{/each}
            </select>
            <p class="hint">Collection unlocks are account-wide (every character). Items go to the bags of this character, or by mail when it is offline.</p>
          </div>
          <label class="check"><input type="checkbox" bind:checked={gift} disabled={hasNonGift} />Send this order as a gift{hasNonGift ? ' (not possible: the cart holds a service or an item that cannot be gifted)' : ''}</label>
          {#if gift}
            <div class="field"><label for="c-to">Recipient (character name on Bronzebeard)</label><input id="c-to" class="input" bind:value={giftTo} maxlength="12" autocomplete="off" /></div>
            <div class="field"><label for="c-msg">Message (optional)</label><textarea id="c-msg" class="input" bind:value={giftMsg} maxlength={shop.config?.giftMessageMax ?? 140} rows="3"></textarea><p class="hint">{giftMsg.length}/{shop.config?.giftMessageMax ?? 140}</p></div>
          {/if}
        {/if}
      </div>
    </section>
    <aside class="summary" aria-labelledby="sum-h">
      <h2 id="sum-h">Order summary</h2>
      {#if shop.config?.test}<p class="test-banner"><strong>Test mode</strong><span>Test payments only.</span></p>{/if}
      <dl>
        <dt>Items</dt><dd>{lines.length}</dd>
        {#if listTotal > total}<dt>You save</dt><dd class="pack__bonus">{listTotal - total} DP</dd>{/if}
        <dt class="total">Total</dt><dd class="total" data-testid="cart-total"><Coin amount={total} {art} /></dd>
        {#if after !== null}<dt>Balance after</dt><dd>{after} DP</dd>{/if}
      </dl>
      {#if error}<p class="field-error" role="alert">{error}</p>{/if}
      {#if !shop.session && shop.ready}<a class="btn btn--primary" href={loginHref()}>Log in to buy</a>
      {:else}
        <button class="btn btn--primary" type="button" disabled={busy || !lines.length || (after !== null && after < 0)} aria-busy={busy} onclick={checkout}>Complete order</button>
        {#if after !== null && after < 0}<a class="btn btn--secondary" href="/shop/points/">Get {-after} more DP</a>{/if}
      {/if}
      <p class="meta">No hidden fees: the price is in DP and is what you pay. You can undo an order for {shop.config?.cancelSecs ?? 60} seconds.</p>
    </aside>
  </div>
{/if}
