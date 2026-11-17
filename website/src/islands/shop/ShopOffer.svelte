<script lang="ts">
  // Offer / bundle detail (spec §13.3, §13.5 #2 #3 #6 #8 #15 #18; P20 redesign): full-bleed product stage with the
  // large picture (render / mount render / framed icon over the category painting) and, when the render pipeline made
  // a model for this offer, the 3D viewer slot; buy box with the price and the real sale end, bundle lines (owned ones
  // struck through, price reduced), item facts, quick buy with ONE confirmation (character picker for services, "log
  // out to apply"), gift with message, wishlist, "Preview in game", related offers, and the 60-second Undo.
  import { onMount, tick as nextTick } from 'svelte';
  import { request } from '../api.ts';
  import { toast } from '../toast.ts';
  import type { Component } from 'svelte';
  import Coin from './Coin.svelte';
  import OfferArt from './OfferArt.svelte';
  import ProductCard from './ProductCard.svelte';
  import SIcon from './SIcon.svelte';
  import { shopLink } from '../../lib/launcher-link.ts';
  import { addToCart, apiErr, boot, cancelOrder, clock, CLASS_NAMES, iconUrl, KIND, left, loginHref, ORIGIN, placeOrder, shop, hasFemale, setGender, takeEarly, tick, toggleWish, visual, type Offer, type Order, type ShopArt } from './shop.svelte.ts';

  // 3D viewer slot: the P20 renders pipeline adds ./ModelViewer.svelte (three.js; props src = .glb URL, poster, label).
  // It loads only on demand (never part of this page's initial JS); until that file exists the button is not shown.
  type ViewerProps = { src: string; poster?: string | null; label: string };
  const VIEWERS = import.meta.glob<{ default: Component<ViewerProps> }>('./ModelViewer.svelte');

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
  let Viewer = $state<Component<ViewerProps> | null>(null);
  let view3d = $state(false);
  async function open3d() {
    const load = VIEWERS['./ModelViewer.svelte'];
    if (!load) return;
    try { Viewer = (await load()).default; view3d = true; } catch { toast('error', 'The 3D viewer could not be loaded.'); }
  }

  async function load(sku: string) {
    try {
      const path = `/shop/offers/${encodeURIComponent(sku)}`;
      const early = takeEarly(path) as Promise<Detail | null> | null;
      o = (early && (await early)) || (await request<Detail>('GET', path));
      document.title = `${o.name} · Atherion Shop`; }
    catch (e) { error = apiErr(e); }
  }
  onMount(async () => {
    tick();
    const sku = new URLSearchParams(location.search).get('sku') ?? '';
    if (!sku) { error = 'No offer selected.'; return; }
    // let the server-rendered loading box paint once before the offer replaces it (a fast cached answer would otherwise
    // swap it in the same frame, making the late, JS-dependent title the page's largest paint)
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
    await Promise.all([boot(), load(sku)]); // the offer request does not wait for the session/config boot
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
  let lineBroken = $state<Record<string, boolean>>({}); // bundle-line thumbnails that failed to load
</script>

{#if error}<div class="notice notice--err" role="alert"><p>{error}</p><p><a href="/shop/browse/">Back to the shop</a></p></div>
{:else if !o}<div class="pdetail pdetail--ghost" aria-busy="true"><div class="pmedia"><div class="pmedia__view"></div></div><div class="pbox"><p class="pbox__kind">Atherion Shop</p><p class="pdetail__title" data-early-title>Loading the offer, its price and details…</p></div></div>
{:else}
  {@const v = visual(art, o, 'hero', shop.gender)}
  <div class="pstage" data-cat={o.category} aria-hidden="true">{#if v.img ?? v.scene}<img src={v.img ?? v.scene} alt="" />{/if}</div>
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/shop/">Shop</a> / <a href={`/shop/browse/?cat=${o.category}`}>{o.categoryName}</a> / <span aria-current="page">{o.name}</span></nav>
  <div class="pdetail" data-testid="offer-detail">
    <div class="pmedia">
      <div class="pmedia__view" class:pmedia__view--tip={!v.img && !view3d} data-cat={o.category}>
        {#if view3d && Viewer && v.model}{#key v.model}<Viewer src={v.model} poster={v.img} label={`3D model of ${o.name}${hasFemale(art, o.sku) ? ` on the ${shop.gender} mannequin` : ''}`} />{/key}
        {:else}<OfferArt offer={o} {art} size="hero" eager />{/if}
        {#if !v.img && !view3d}
          <!-- in-game style tooltip next to the framed icon (real offer data; decorative duplicate of the buy box) -->
          <div class="ptip" aria-hidden="true">
            <strong class={`q-${o.quality}`}>{o.name}</strong>
            <p class="w">{KIND[o.kind]}{o.traits.accountUnlock ? ' · Account-wide' : ''}</p>
            {#if o.item?.requiredLevel && o.item.requiredLevel > 1}<p class="w">Requires level {o.item.requiredLevel}</p>{/if}
            {#if classes.length}<p class="w">Classes: {classes.join(', ')}</p>{/if}
            {#if o.kind === 'bundle'}<p class="g">{o.lineCount} items</p>{/if}
            {#if o.item?.description}<p class="y">“{o.item.description}”</p>{/if}
            <p class="g">{o.kind === 'vanity' ? 'Unlocked in your Vanity Collection at once.' : o.kind === 'service' ? 'Applied to the character you pick.' : 'Delivered to your bags or by mail.'}</p>
          </div>
        {/if}
        {#if hasFemale(art, o.sku)}
          <div class="pmedia__sex" role="group" aria-label="Mannequin">
            <button type="button" aria-pressed={shop.gender === 'male'} onclick={() => setGender('male')}>Male</button>
            <button type="button" aria-pressed={shop.gender === 'female'} onclick={() => setGender('female')}>Female</button>
          </div>
        {/if}
        {#if v.model && VIEWERS['./ModelViewer.svelte']}
          <button class="pmedia__3d" type="button" aria-pressed={view3d} onclick={() => (view3d ? (view3d = false) : open3d())}><SIcon name="rotate" />{view3d ? 'Back to the picture' : 'View in 3D'}</button>
        {/if}
      </div>
      {#if o.preview.inGame}
        <div class="pmedia__note">
          <button class="btn btn--small btn--ghost" type="button" onclick={preview}><SIcon name="eye" />Preview in game</button>
          <p class="meta">Opens the try-on in game, on your own character.</p>
        </div>
      {/if}
    </div>
    <div class="pbox">
      <p class="pbox__kind" data-cat={o.category}>{o.categoryName} · {KIND[o.kind]}</p>
      <h1 class={`pdetail__title q-${o.quality}`}>{o.name}</h1>
      <ul class="facts" aria-label="About this offer">
        {#if o.traits.accountUnlock}<li><SIcon name="user" size={15} />Account-wide: all your characters</li>{/if}
        {#if o.traits.giftable}<li><SIcon name="gift" size={15} />Can be gifted</li>{/if}
        {#if o.traits.refundable}<li><SIcon name="shield" size={15} />Refund request within {shop.config?.refundDays ?? 14} days if unused</li>{/if}
        <li><SIcon name="star" size={15} />{ORIGIN[o.origin] ?? o.origin}</li>
        {#if o.maxPerAccount}<li><SIcon name="lock" size={15} />Limit {o.maxPerAccount} per account</li>{/if}
      </ul>
      <div class="pbox__price">
        {#if price !== null}<Coin amount={price} {art} big />{#if o.listPriceDp !== null && o.listPriceDp !== price}<Coin amount={o.listPriceDp} {art} strike />{/if}
        {:else if o.priceVp !== null}<Coin amount={o.priceVp} cur="VP" {art} big />{/if}
        {#if o.discountPct}<span class="badge badge--sale">−{o.discountPct}%</span>{/if}
      </div>
      {#if o.saleEndsAt}<p class="pcard__ends"><SIcon name="clock" size={14} />{o.saleLabel ?? 'Sale'} ends in {left(o.saleEndsAt, clock.now)} ({new Date(o.saleEndsAt).toLocaleString()})</p>{/if}
      {#if o.availableTo}<p class="pcard__ends"><SIcon name="clock" size={14} />Available until {new Date(o.availableTo).toLocaleString()}</p>{/if}
      {#if o.bundlePriceDp !== null}<p class="pack__bonus">You already own {o.ownedLines.length} of {o.lineCount} items: they are taken off the price.</p>{/if}
      {#if after !== null && o.purchasable}<p class="pbox__after" class:pbox__after--low={after < 0}>Balance after buying: {after} DP{after < 0 ? ' — not enough Donation Points' : ''}</p>{/if}
      <div class="pbox__cta">
        {#if o.owned}<p class="pcard__owned pbox__owned"><SIcon name="check" />In your collection: deliver it to your bags from the Vanity Collection in game.</p>
        {:else if o.purchasable}
          <button class="btn btn--primary" type="button" onclick={() => openDlg('buy')}>Buy now</button>
          <button class="btn btn--secondary" type="button" onclick={() => addToCart(o!)}><SIcon name="cart" />Add to cart</button>
        {/if}
      </div>
      <div class="pbox__more">
        {#if o.traits.giftable}<button class="btn btn--small" type="button" onclick={() => openDlg('gift')}><SIcon name="gift" />Send as a gift</button>{/if}
        {#if shopLink(o.sku)}<a class="btn btn--small" href={shopLink(o.sku)} data-testid="shop-launcher" title="Opens this offer in the Atherion launcher"><SIcon name="play" />Open in launcher</a>{/if}
        <button class="btn btn--small" type="button" aria-pressed={isWished} onclick={async () => { const r = await toggleWish({ ...o!, wishlisted: isWished }); if (r !== null) wished = r; }}><SIcon name="heart" />{isWished ? 'On your wishlist' : 'Wishlist'}</button>
      </div>
      <p class="pbox__fine">The price is in Donation Points and is what you pay: no hidden fees. You can undo an order for {shop.config?.cancelSecs ?? 60} seconds.</p>
    </div>
  </div>
  {#if o.lines.length || o.item}
    <div class="pinfo">
      {#if o.lines.length}
        <section aria-labelledby="h-lines">
          <h2 id="h-lines">This bundle includes</h2>
          <ul class="lines">
            {#each o.lines as l (l.sku)}
              <!-- v3: the content's own product render as the thumbnail (else its icon); a picture that fails shows the glyph -->
              {@const li = visual(art, { sku: l.sku, name: l.name, icon: l.icon, category: null }, 'card').img ?? iconUrl(art, l.icon)}
              <li class={`q-border-${l.quality}`}>{#if li && !lineBroken[l.sku]}<img class="lthumb" src={li} alt="" width="48" height="48" loading="lazy" decoding="async" onerror={() => (lineBroken[l.sku] = true)} />{:else}<span class="lglyph"><SIcon name="star" size={16} /></span>{/if}
                <span class={l.owned ? 'owned' : `q-${l.quality}`}>{l.name}</span>{#if l.owned}<span class="visually-hidden">(already owned, not charged)</span>{/if}
                <span class="r">{#if l.owned}<span class="badge badge--owned">Owned</span>{:else if l.priceDp}<Coin amount={l.priceDp} {art} />{/if}</span></li>
            {/each}
          </ul>
        </section>
      {/if}
      {#if o.item}
        <section aria-labelledby="h-details">
          <h2 id="h-details">Details</h2>
          <dl class="kvs">
            {#if o.kind === 'service'}<dt>How it works</dt><dd>Pick the character, then log out: the change is offered at character select (“log out to apply”).</dd>{/if}
            {#if o.item.requiredLevel > 1}<dt>Requires level</dt><dd>{o.item.requiredLevel}</dd>{/if}
            {#if classes.length}<dt>Classes</dt><dd>{classes.join(', ')}</dd>{/if}
            <dt>Delivery</dt><dd>{o.kind === 'vanity' ? 'Unlocked in your Vanity Collection at once, for every character' : o.kind === 'service' ? 'Applied to the chosen character' : 'To your bags if the character is online, otherwise by in-game mail'}</dd>
          </dl>
        </section>
      {/if}
    </div>
  {/if}
  {#if o.related.length}
    <section class="srow" aria-labelledby="h-rel"><div class="sec-head"><div><p class="eyebrow">You may also like</p><h2 id="h-rel">More in {o.categoryName}</h2></div></div><div class="hscroll">{#each o.related as r (r.sku)}<ProductCard offer={r} {art} />{/each}</div></section>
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
              <div class="field"><label for="g-to">Recipient (character name on Atherion)</label><input id="g-to" class="input" bind:value={giftTo} maxlength="12" autocomplete="off" required /></div>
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
