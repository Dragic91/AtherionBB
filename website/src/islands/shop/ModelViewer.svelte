<script lang="ts">
  // P20 interactive model viewer (docs/systems/P20-shop-renders.md §5). Mounted by ShopOffer.svelte's "View in 3D" slot
  // (loaded on demand via import.meta.glob, so three.js is never in a page's initial JS). Props: src = the offer's
  // model.glb URL (shop-renders/<sku>/model.glb, copied by scripts/copy-client-art.ts into private builds only),
  // poster = the hero render shown until the model is ready, label = accessible name of the 3D view.
  // Rotate (drag / arrow keys via OrbitControls), zoom (wheel / pinch), idle animation + the model's own M2 animations.
  import { onDestroy, onMount } from 'svelte';

  let { src, poster = null, label }: { src: string; poster?: string | null; label: string } = $props();

  let host = $state<HTMLDivElement | null>(null);
  let loading = $state(true);
  let failed = $state(false);
  let clips = $state<string[]>([]);
  let current = $state('Stand');
  type Viewer = { load(u: string): Promise<string[]>; play(n: string): boolean; dispose(): void };
  let viewer: Viewer | null = null;

  const LABEL: Record<string, string> = { Stand: 'Idle', Walk: 'Walk', Run: 'Run', Fly: 'Fly', MountSpecial: 'Special', EmoteTalk: 'Talk' };
  const shown = $derived(clips.filter((c) => c in LABEL));

  onMount(async () => {
    try {
      const [THREE, { GLTFLoader }, { OrbitControls }, { ShopModelViewer }] = await Promise.all([
        // @ts-ignore three ships without type declarations (no @types/three dependency)
        import('three'),
        // @ts-ignore three ships its addons without type declarations
        import('three/examples/jsm/loaders/GLTFLoader.js'),
        // @ts-ignore three ships its addons without type declarations
        import('three/examples/jsm/controls/OrbitControls.js'),
        // @ts-ignore plain JS module shared with tools/shop-renders
        import('../../lib/shop-viewer/viewer.js'),
      ]);
      viewer = new ShopModelViewer(host as HTMLDivElement, { THREE, GLTFLoader, OrbitControls }) as Viewer;
      clips = await viewer.load(src);
    } catch {
      failed = true;
      viewer?.dispose();
      viewer = null;
    } finally {
      loading = false;
    }
  });
  onDestroy(() => viewer?.dispose());

  function play(name: string) {
    if (viewer?.play(name)) current = name;
  }
</script>

<figure class="mv" data-testid="model-viewer">
  <div class="mv__stage" bind:this={host} role="img" aria-label={label} class:mv__stage--live={!loading && !failed}>
    {#if poster && (loading || failed)}<img class="mv__poster" src={poster} alt="" decoding="async" />{/if}
    {#if loading}<span class="mv__status" role="status">Loading 3D model…</span>{/if}
    {#if failed}<span class="mv__status" role="status">3D preview unavailable</span>{/if}
  </div>
  {#if !failed && shown.length > 1}
    <div class="mv__anims" role="group" aria-label="Animation">
      {#each shown as c (c)}
        <button type="button" aria-pressed={current === c} onclick={() => play(c)}>{LABEL[c]}</button>
      {/each}
    </div>
  {/if}
  {#if !loading && !failed}<figcaption class="mv__hint">Drag to rotate · scroll or pinch to zoom</figcaption>{/if}
</figure>

<style>
  .mv { position: relative; margin: 0; width: 100%; }
  .mv__stage { position: relative; aspect-ratio: 4 / 3; border-radius: 12px; overflow: hidden;
    background: radial-gradient(75% 75% at 50% 44%, #3a2b20 0%, #211a15 45%, #0d0b0a 100%); }
  .mv__stage--live { cursor: grab; }
  .mv__stage--live:active { cursor: grabbing; }
  .mv__poster { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .mv__status { position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%); padding: 4px 10px; border-radius: 999px;
    background: rgb(0 0 0 / 0.6); color: #f3eee8; font-size: 0.8rem; }
  .mv__anims { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .mv__anims button { min-height: 32px; padding: 4px 12px; border-radius: 999px; border: 1px solid rgb(255 255 255 / 0.18);
    background: transparent; color: inherit; font-size: 0.8rem; cursor: pointer; }
  .mv__anims button[aria-pressed='true'] { border-color: var(--color-primary, #e8731c); color: var(--color-primary, #e8731c); }
  .mv__anims button:focus-visible { outline: 2px solid var(--color-primary, #e8731c); outline-offset: 2px; }
  .mv__hint { margin-top: 6px; font-size: 0.75rem; opacity: 0.75; }
</style>
