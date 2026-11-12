<script lang="ts">
  // Offer / bundle detail (spec §13.3, §13.5 #2 #3 #6 #8 #15 #18): art + client icon, price with the real sale end,
  // bundle lines (owned ones struck through, price reduced), item facts, quick buy with ONE confirmation (character
  // picker for services, "log out to apply"), gift with message, wishlist, "Preview in game", related offers, and the
  // 60-second Undo after buying.
  import { onMount, tick as nextTick } from 'svelte';
  import { request } from '../api.ts';
  import { toast } from '../toast.ts';
  import Coin from './Coin.svelte';
  import ProductCard from './ProductCard.svelte';
  import SIcon from './SIcon.svelte';
  import { addToCart, apiErr, bannerFor, boot, cancelOrder, clock, CLASS_NAMES, iconUrl, KIND, left, loginHref, ORIGIN, placeOrder, shop, tick, toggleWish, type Offer, type Order, type ShopArt } from './shop.svelte.ts';

  interface Line { sku: string; name: string; kind: string; quality: number; icon: string | null; itemId: number | null; priceDp: number | null; owned: boolean | null }
  interface Item { id: number; itemLevel: number; requiredLevel: number; allowableClass: number; description: string | null }
  type Detail = Offer & { lines: Line[]; item: Item | null; related: Offer[]; preview: { inGame: boolean } };
  interface Char { guid: number; name: string; level: number; race: string; class: string; online: boolean }

  let { art = null }: { art?: ShopArt | null } = $props();
  let o = $state<Detail | null>(null);
  let error = $state('');
  let chars = $state<Char[]>([]);
  let mode = $state<'buy' | 'gift' | null>(null);
  let dlg: HTMLDialogElement | undefined = $state();
  let target = $state('');
  let giftTo = $state('');
  let giftMsg = $state('');
  let busy = $state(false);
  let formErr = $state('');
  let done = $state<Order | null>(null);
  let wished = $state<boolean | null>(null);

  async function load(sku: string) {
    try { o = await request<Detail>('GET', `/shop/offers/${encodeURIComponent(sku)}`); document.title = `${o.name} · Bronzebeard Shop`; }
    catch (e) { error = apiErr(e); }
  }
  onMount(async () => {
    tick();
    const sku = new URLSearchParams(location.search).get('sku') ?? '';
    await boot();
    if (!sku) { error = 'No offer selected.'; return; }
    await load(sku);
  });
  const price = $derived(o?.finalPriceDp ?? null);
  const after = $derived(shop.wallet && price !== null ? shop.wallet.dp - price : null);
  const classes = $derived(o?.item && o.item.allowableClass !== -1 && o.item.allowableClass !== 0 ? CLASS_NAMES.filter((n, i) => n && (o!.item!.allowableClass & (1 << i))) : []);
  const isWished = $derived(wished ?? o?.wishlisted ?? false);

  async function openDlg(m: 'buy' | 'gift') {
    if (!shop.session) { location.assign(loginHref()); return; }
    mode = m; formErr = ''; done = null;
    if (!chars.length) { try { chars = await request<Char[]>('GET', '/account/characters'); } catch { chars = []; } }
    await nextTick();
    dlg?.showModal();
  }
  async function confirm(e: SubmitEvent) {
    e.preventDefault();
    if (!o) return;
    formErr = '';
    if (o.kind === 'service' && !target) { formErr = 'Pick the character this service is for.'; return; }
    if (mode === 'gift' && !giftTo.trim()) { formErr = 'Enter the name of the character who gets the gift.'; return; }
    busy = true;
    try {
      done = await placeOrder({
        lines: [{ sku: o.sku }],
        ...(target ? { target: { guid: Number(target) } } : {}),
        ...(mode === 'gift' ? { gift: { toCharacter: giftTo.trim(), message: giftMsg.trim() } } : {}),
      });
      await load(o.sku);
    } catch (err) { formErr = apiErr(err); }
    finally { busy = false; }
  }
  async function undo() {
    if (!done || !o) return;
    try { done = await cancelOrder(done.id); toast('success', 'Order cancelled. Your points are back.'); await load(o.sku); }
    catch (e) { toast('error', apiErr(e)); }
  }
  async function preview() {
    if (!o) return;
    if (!shop.session) { location.assign(loginHref()); return; }
    try { await request('POST', `/shop/offers/${encodeURIComponent(o.sku)}/preview`); toast('success', 'Sent to the game: the try-on opens on your character at the next login or within a few seconds if you are online.'); }
    catch (e) { toast('error', apiErr(e)); }
  }
</script>

{#if error}<div class="notice notice--err" role="alert"><p>{error}</p><p><a href="/shop/browse/">Back to the shop</a></p></div>
{:else if !o}<p class="muted" aria-busy="true">Loading…</p>
{:else}
  {@const banner = bannerFor(art, o.name)}
  {@const icon = iconUrl(art, o.icon)}
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/shop/">Shop</a> / <a href={`/shop/browse/?cat=${o.category}`}>{o.categoryName}</a> / <span aria-current="page">{o.name}</span></nav>
  <div class="pdetail srow" data-testid="offer-detail">
    <div>
      <div class="pdetail__art">
        {#if banner}<img class="pcard__banner" src={banner} alt="" />{/if}
        <span class={`pcard__icon q-border-${o.quality}`}>{#if icon}<img src={icon} alt="" width="88" height="88" />{:else}<SIcon name={o.kind === 'bundle' ? 'package' : 'star'} size={40} />{/if}</span>
      </div>
      {#if o.preview.inGame}
        <button class="btn btn--small srow" type="button" onclick={preview}><SIcon name="eye" />Preview in game</button>
        <p class="meta">There is no 3D viewer on the web: the try-on opens in game, on your own character.</p>
      {/if}
    </div>
    <div>
      <p class="eyebrow">{o.categoryName} · {KIND[o.kind]}</p>
      <h1 class={`pdetail__title q-${o.quality}`}>{o.name}</h1>
      <div class="facts">
        {#if o.traits.accountUnlock}<span class="tag">Account-wide: all your characters</span>{/if}
        {#if o.traits.giftable}<span class="tag">Can be gifted</span>{/if}
        {#if o.traits.refundable}<span class="tag">Refund request within {shop.config?.refundDays ?? 14} days if unused</span>{/if}
        <span class="tag">{ORIGIN[o.origin] ?? o.origin}</span>
        {#if o.maxPerAccount}<span class="tag">Limit {o.maxPerAccount} per account</span>{/if}
      </div>
      <div class="pbuy">
        <div class="pbuy__price">
          {#if price !== null}<Coin amount={price} {art} big />{#if o.listPriceDp !== null && o.listPriceDp !== price}<Coin amount={o.listPriceDp} {art} strike />{/if}
          {:else if o.priceVp !== null}<Coin amount={o.priceVp} cur="VP" {art} big />{/if}
          {#if o.discountPct}<span class="badge badge--sale">−{o.discountPct}%</span>{/if}
        </div>
        {#if o.saleEndsAt}<p class="pcard__ends"><SIcon name="clock" size={14} />{o.saleLabel ?? 'Sale'} ends in {left(o.saleEndsAt, clock.now)} ({new Date(o.saleEndsAt).toLocaleString()})</p>{/if}
        {#if o.availableTo}<p class="pcard__ends"><SIcon name="clock" size={14} />Available until {new Date(o.availableTo).toLocaleString()}</p>{/if}
        {#if o.bundlePriceDp !== null}<p class="pack__bonus">You already own {o.ownedLines.length} of {o.lineCount} items: they are taken off the price.</p>{/if}
        {#if after !== null && o.purchasable}<p class="meta">Balance after buying: {after} DP{after < 0 ? ' — not enough Donation Points' : ''}</p>{/if}
        <div class="btn-row">
          {#if o.owned}<span class="pcard__owned"><SIcon name="check" />In your collection: deliver it to your bags from the Vanity Collection in game.</span>
          {:else if o.purchasable}
            <button class="btn btn--primary" type="button" onclick={() => openDlg('buy')}>Buy now</button>
            <button class="btn btn--secondary" type="button" onclick={() => addToCart(o!)}><SIcon name="cart" />Add to cart</button>
          {/if}
          {#if o.traits.giftable}<button class="btn btn--small" type="button" onclick={() => openDlg('gift')}><SIcon name="gift" />Send as a gift</button>{/if}
          <button class="btn btn--small" type="button" aria-pressed={isWished} onclick={async () => { const r = await toggleWish({ ...o!, wishlisted: isWished }); if (r !== null) wished = r; }}><SIcon name="heart" />{isWished ? 'On your wishlist' : 'Wishlist'}</button>
        </div>
      </div>
      {#if o.lines.length}
        <h2>This bundle includes</h2>
        <ul class="lines srow">
          {#each o.lines as l (l.sku)}
            {@const li = iconUrl(art, l.icon)}
            <li>{#if li}<img src={li} alt="" width="32" height="32" />{:else}<span class="lglyph"><SIcon name="star" size={16} /></span>{/if}
              <span class={l.owned ? 'owned' : `q-${l.quality}`}>{l.name}</span>{#if l.owned}<span class="visually-hidden">(already owned, not charged)</span>{/if}
              <span class="r">{#if l.owned}<span class="badge badge--owned">Owned</span>{:else if l.priceDp}<Coin amount={l.priceDp} {art} />{/if}</span></li>
          {/each}
        </ul>
      {/if}
      {#if o.item}
        <dl class="kvs srow">
          {#if o.kind === 'service'}<dt>How it works</dt><dd>Pick the character, then log out: the change is offered at character select (“log out to apply”).</dd>{/if}
          {#if o.item.requiredLevel > 1}<dt>Requires level</dt><dd>{o.item.requiredLevel}</dd>{/if}
          {#if classes.length}<dt>Classes</dt><dd>{classes.join(', ')}</dd>{/if}
          <dt>Delivery</dt><dd>{o.kind === 'vanity' ? 'Unlocked in your Vanity Collection at once, for every character' : o.kind === 'service' ? 'Applied to the chosen character' : 'To your bags if the character is online, otherwise by in-game mail'}</dd>
        </dl>
      {/if}
    </div>
  </div>
  {#if o.related.length}
    <section class="srow" aria-labelledby="h-rel"><div class="sec-head"><h2 id="h-rel">More in {o.categoryName}</h2></div><div class="hscroll">{#each o.related as r (r.sku)}<ProductCard offer={r} {art} />{/each}</div></section>
  {/if}

  {#if mode}
    <dialog class="sdlg" bind:this={dlg} onclose={() => (mode = null)} aria-labelledby="buy-h">
      {#if done}
        <h2 id="buy-h">{done.state === 'cancelled' ? 'Order cancelled' : mode === 'gift' ? 'Gift sent' : 'Thank you!'}</h2>
        {#if done.state === 'cancelled'}<p>Nothing was delivered and {done.totalDp} DP are back in your balance.</p>
        {:else}
          <p>Order <span class="mono">{done.id}</span>: {done.totalDp} DP. {mode === 'gift' ? `${giftTo} receives it in game with your message.` : 'It is delivered in game within seconds; you get a toast and a chat line.'}</p>
          {#if done.canCancel && done.cancelUntil && Date.parse(done.cancelUntil) > clock.now}<p class="meta">Changed your mind? You can undo for {left(done.cancelUntil, clock.now)}.</p>{/if}
        {/if}
        <div class="btn-row">
          {#if done.canCancel && done.cancelUntil && Date.parse(done.cancelUntil) > clock.now}<button class="btn btn--secondary" type="button" onclick={undo}>Undo</button>{/if}
          <a class="btn btn--small" href="/shop/orders/">Your orders</a><button class="btn btn--small" type="button" onclick={() => dlg?.close()}>Close</button>
        </div>
      {:else}
        <form onsubmit={confirm} novalidate>
          <h2 id="buy-h">{mode === 'gift' ? `Send ${o.name} as a gift` : `Buy ${o.name}`}</h2>
          {#if shop.config?.test}<p class="test-banner"><strong>Test mode</strong><span>Points here come from test payments.</span></p>{/if}
          <div class="stack">
            {#if mode === 'gift'}
              <div class="field"><label for="g-to">Recipient (character name on Bronzebeard)</label><input id="g-to" class="input" bind:value={giftTo} maxlength="12" autocomplete="off" required /></div>
              <div class="field"><label for="g-msg">Message (optional)</label><textarea id="g-msg" class="input" bind:value={giftMsg} maxlength={shop.config?.giftMessageMax ?? 140} rows="3"></textarea><p class="hint">{giftMsg.length}/{shop.config?.giftMessageMax ?? 140}</p></div>
            {/if}
            {#if o.kind === 'service' || chars.length}
              <div class="field">
                <label for="b-char">{mode === 'gift' ? 'Signed as (your character)' : o.kind === 'service' ? 'Character' : 'Deliver to'}</label>
                <select id="b-char" class="input" bind:value={target}>
                  {#if o.kind !== 'service'}<option value="">{mode === 'gift' ? 'Any of my characters' : o.kind === 'vanity' ? 'Account-wide (all characters)' : 'My most recently played character'}</option>{:else}<option value="" disabled>Pick a character</option>{/if}
                  {#each chars as c (c.guid)}<option value={String(c.guid)}>{c.name} · {c.level} {c.race} {c.class}{c.online ? ' (online)' : ''}</option>{/each}
                </select>
                {#if o.kind === 'service'}<p class="hint">Log the character out after buying: the change is applied at character select.</p>{/if}
              </div>
            {/if}
            <dl class="kvs"><dt>Price</dt><dd>{#if price !== null}<Coin amount={price} {art} />{/if}</dd>{#if after !== null}<dt>Balance after</dt><dd>{after} DP</dd>{/if}</dl>
            {#if formErr}<p class="field-error" role="alert">{formErr}</p>{/if}
          </div>
          <div class="btn-row srow">
            <button class="btn btn--primary" type="submit" disabled={busy} aria-busy={busy}>{mode === 'gift' ? 'Send gift' : 'Confirm purchase'}</button>
            <button class="btn btn--small" type="button" onclick={() => dlg?.close()}>Cancel</button>
            {#if after !== null && after < 0}<a class="btn btn--tertiary" href="/shop/points/">Get Donation Points</a>{/if}
          </div>
        </form>
      {/if}
    </dialog>
  {/if}
{/if}
