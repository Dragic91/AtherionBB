<script lang="ts">
  // Wishlist with sale alerts (spec §13.5 #5): the live heart, plus an opt-in notice when a wishlisted offer goes on
  // sale (shown here, in the shop bar and in the launcher badge).
  import { onMount } from 'svelte';
  import { request, requireSession } from '../api.ts';
  import { toast } from '../toast.ts';
  import ProductCard from './ProductCard.svelte';
  import { apiErr, boot, type Offer, type ShopArt } from './shop.svelte.ts';

  type Wish = Offer & { notifySale: boolean; available: boolean };
  let { art = null }: { art?: ShopArt | null } = $props();
  let items = $state<Wish[] | null>(null);
  let error = $state('');
  async function load() { try { items = (await request<{ items: Wish[] }>('GET', '/shop/wishlist')).items; } catch (e) { error = apiErr(e); } }
  onMount(async () => { if (!(await requireSession())) return; await boot(); await load(); });
  async function alert(w: Wish, on: boolean) {
    try { await request('PUT', `/shop/wishlist/${encodeURIComponent(w.sku)}`, { notifySale: on }); w.notifySale = on; toast('success', on ? `We tell you when ${w.name} goes on sale.` : `No sale alerts for ${w.name}.`); }
    catch (e) { toast('error', apiErr(e)); }
  }
</script>

{#if error}<p class="field-error" role="alert">{error}</p>
{:else if !items}<p class="muted" aria-busy="true">Loading…</p>
{:else if items.length === 0}<div class="notice"><h2>Your wishlist is empty</h2><p>Tap the heart on any offer to keep it here. You can ask to be told when it goes on sale.</p><p><a href="/shop/browse/">Browse the shop</a></p></div>
{:else}
  <p class="results-meta">{items.length} {items.length === 1 ? 'item' : 'items'} · {items.filter((i) => i.salePriceDp !== null).length} on sale now</p>
  <div class="pgrid" data-testid="wishlist">
    {#each items as w (w.sku)}
      <div>
        <ProductCard offer={w} {art} />
        <label class="check srow"><input type="checkbox" checked={w.notifySale} onchange={(e) => alert(w, e.currentTarget.checked)} />Tell me when it is on sale</label>
      </div>
    {/each}
  </div>
{/if}
