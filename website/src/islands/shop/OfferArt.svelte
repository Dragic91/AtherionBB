<script lang="ts">
  // Product picture (spec §13.1, P20 redesign, v3 renders): the offer's own studio render, a captured mount render, or
  // its item icon large in a quality-coloured frame over the category's surface. While a picture loads a skeleton
  // shimmer shows; a picture that fails to load (or is missing) falls back to the designed icon/glyph surface, so a card
  // is never black or empty. Builds without client art draw the category's colour field and a line glyph instead.
  // Decorative (the name is always next to it).
  import SIcon from './SIcon.svelte';
  import { GLYPH, shop, visual, type ShopArt } from './shop.svelte.ts';
  type Look = { sku: string; name: string; icon: string | null; category: string | null; kind?: string; quality?: number | null };
  let { offer, art = null, size = 'card', eager = false }: { offer: Look; art?: ShopArt | null; size?: 'card' | 'hero' | 'thumb'; eager?: boolean } = $props();
  const v = $derived(visual(art, offer, size === 'hero' ? 'hero' : 'card', shop.gender)); // armor: the viewer's mannequin choice
  const glyph = $derived(offer.kind === 'bundle' ? 'package' : GLYPH[offer.category ?? ''] ?? 'star');
  let broken = $state(false); // the icon in the fallback frame failed
  let failed = $state<string | null>(null); // src of the main picture that failed to load
  let loaded = $state<string | null>(null); // src of the main picture that finished loading
  let pic = $state<HTMLImageElement | null>(null);
  const img = $derived(v.img && failed !== v.img ? v.img : null);
  const loading = $derived(!!img && loaded !== img);
  // a cached picture can finish before hydration: no load event then
  $effect(() => { if (pic && img && pic.complete) { if (pic.naturalWidth) loaded = img; else failed = img; } });
</script>

<div class={`oart oart--${size} q-border-${offer.quality ?? 1}`} class:oart--full={!!img && !v.cut} class:oart--cut={!!img && v.cut} class:oart--render={!!img && v.kind === 'render' && !v.cut} class:oart--loading={loading} data-cat={offer.category ?? undefined}>
  {#if img && v.cut}
    {#if v.scene}<img class="oart__scene" src={v.scene} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" />{/if}
    <img class="oart__cut" bind:this={pic} src={img} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" onload={() => (loaded = img)} onerror={() => (failed = img)} />
  {:else if img}
    <img class="oart__img" bind:this={pic} src={img} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" onload={() => (loaded = img)} onerror={() => (failed = img)} />
  {:else}
    {#if v.scene}<img class="oart__scene" src={v.scene} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" />{:else}<span class="oart__mark" aria-hidden="true"><SIcon name={glyph} size={size === 'hero' ? 320 : 180} stroke={0.6} /></span>{/if}
    <span class="pframe">{#if v.icon && !broken}<img src={v.icon} alt="" width="64" height="64" loading={eager ? 'eager' : 'lazy'} onerror={() => (broken = true)} />{:else}<SIcon name={glyph} size={size === 'hero' ? 56 : size === 'thumb' ? 20 : 34} stroke={1.6} />{/if}</span>
  {/if}
  {#if loading}<span class="oart__skel" aria-hidden="true"></span>{/if}
</div>
