<script lang="ts">
  // Shop sub-navigation + the balance widget every shop page shows (spec §5.4/§13.1): DP (and VP when > 0) with the
  // coin, "+" to buy more, pending deliveries, unseen notices and the cart. Below 768 px the balance moves to a bar
  // fixed at the bottom of the screen (§13.3 mobile layout). TEST mode is always labelled (§9.5). The cart button opens
  // the mini-cart drawer (CartDrawer); the full cart page is one click further.
  import { onMount } from 'svelte';
  import Coin from './Coin.svelte';
  import SIcon from './SIcon.svelte';
  import { boot, loginHref, shop, type ShopArt } from './shop.svelte.ts';

  let { current = '', art = null }: { current?: string; art?: ShopArt | null } = $props();
  const LINKS: Array<[string, string]> = [['/shop/', 'Home'], ['/shop/browse/', 'Browse'], ['/shop/points/', 'Donation Points'], ['/shop/wishlist/', 'Wishlist'], ['/shop/orders/', 'Orders']];
  let login = $state('/account/login/');
  onMount(() => { login = loginHref(); boot(); });
  const w = $derived(shop.wallet);
  // the mini-cart drawer is loaded the first time it is needed (not part of every shop page's initial JS)
  let drawerOn = $state(false);
  $effect(() => { if (shop.drawer) drawerOn = true; });
</script>

<div class="shopbar" data-testid="shopbar">
  <nav class="shopbar__nav" aria-label="Shop">
    {#each LINKS as [href, label]}<a {href} aria-current={current === href ? 'page' : undefined}>{label}</a>{/each}
  </nav>
  <div class="shopbar__end">
    {#if shop.config?.test}<span class="test-pill" title="Payments use the mock provider: no real money">Test mode</span>{/if}
    {#if shop.ready && !shop.session}
      <a class="btn btn--small" href={login}>Log in to buy</a>
    {:else if w}
      <a class="balance" href="/shop/orders/?tab=ledger" data-testid="balance"><span class="visually-hidden">Balance:</span>
        <Coin amount={w.dp} {art} />{#if w.vp > 0}<Coin amount={w.vp} cur="VP" {art} />{/if}
        {#if w.locked}<span class="badge badge--err">Locked</span>{/if}
      </a>
      <a class="iconbtn" href="/shop/points/" aria-label="Get more Donation Points"><SIcon name="plus" /></a>
      <a class="iconbtn" href="/shop/orders/">
        <SIcon name="bell" /><span class="visually-hidden">Orders{w.pending ? `, ${w.pending} waiting for delivery` : ''}{w.unseenNotices ? `, ${w.unseenNotices} new notices` : ''}</span>{#if w.unseenNotices + w.pending > 0}<span class="dot" data-testid="notice-count" aria-hidden="true">{w.unseenNotices + w.pending}</span>{/if}
      </a>
    {/if}
    <button class="iconbtn iconbtn--cart" type="button" data-testid="cart-link" aria-haspopup="dialog" onclick={() => { shop.added = ''; shop.drawer = true; }}><SIcon name="cart" /><span class="visually-hidden">Cart, {shop.cart.length} items</span>{#if shop.cart.length}<span class="dot" aria-hidden="true">{shop.cart.length}</span>{/if}</button>
  </div>
</div>

{#if drawerOn}{#await import('./CartDrawer.svelte') then m}<m.default {art} />{/await}{/if}

{#if w}
  <nav class="mbar" aria-label="Balance and cart">
    <a href="/shop/points/" class="mbar__bal"><Coin amount={w.dp} {art} /><span class="mbar__plus" aria-hidden="true">+</span><span class="visually-hidden">Get more Donation Points</span></a>
    <a href="/shop/orders/" class="mbar__btn"><SIcon name="package" /><span>Orders</span></a>
    <a href="/shop/cart/" class="mbar__btn"><SIcon name="cart" /><span>Cart{shop.cart.length ? ` (${shop.cart.length})` : ''}</span></a>
  </nav>
{/if}
