<script lang="ts">
  // A points amount with its currency mark: the client's DP coin / the live VP icon in builds with client art, a
  // neutral gold disc with the letters otherwise. Screen readers get "1,200 Donation Points".
  import { num, type ShopArt } from './shop.svelte.ts';
  let { amount, cur = 'DP', art = null, strike = false, big = false }: { amount: number; cur?: 'DP' | 'VP'; art?: ShopArt | null; strike?: boolean; big?: boolean } = $props();
  const label = $derived(cur === 'DP' ? 'Donation Points' : 'Loyalty Points');
  const img = $derived(art && (cur === 'DP' ? art.dp : art.vp) ? `${art.base}shop-${cur.toLowerCase()}.webp` : null);
</script>

<span class="coin" class:coin--strike={strike} class:coin--big={big} class:coin--vp={cur === 'VP'}>
  {#if img}<img src={img} alt="" width="20" height="20" />{:else}<span class="coin__disc" aria-hidden="true">{cur}</span>{/if}
  <span class="coin__n" aria-hidden="true">{num(amount)}</span><span class="visually-hidden">{strike ? 'was ' : ''}{num(amount)} {label}</span>
</span>
