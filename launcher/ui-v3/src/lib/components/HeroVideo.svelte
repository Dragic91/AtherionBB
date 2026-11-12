<script lang="ts">
  // Cinematic hero background: poster first, then the silent seamless loop fades in once it is actually playing.
  // Plays only while `active`, the window is visible and motion is allowed (reduced motion / freeze = poster only).
  // Missing loop -> poster stays; missing poster -> the still key art; missing still -> the parent's surface.
  import { art, artFallback, heroPoster, heroVideo, type HeroLoop } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import { onMount } from "svelte";

  let { loop, active = true, position, zoom }: { loop: HeroLoop; active?: boolean; position?: string; zoom?: number } = $props();

  let video = $state<HTMLVideoElement>();
  let playing = $state(false);
  let broken = $state(false);
  let visible = $state(typeof document === "undefined" ? true : document.visibilityState === "visible");
  const motion = $derived(!app.reducedMotion && !app.freeze);
  const want = $derived(active && visible && motion && !broken);

  onMount(() => {
    const vis = () => (visible = document.visibilityState === "visible");
    document.addEventListener("visibilitychange", vis);
    return () => document.removeEventListener("visibilitychange", vis);
  });

  $effect(() => {
    const v = video;
    if (!v) return;
    if (want) {
      v.muted = true;
      v.play().catch(() => {});
    } else {
      v.pause();
    }
  });
  // the art cache / launcher-art layer just arrived (first run): a loop that failed before gets one fresh try
  let epoch = $state(0);
  let seenArt: unknown = app.clientArt;
  $effect(() => {
    const a = app.clientArt;
    if (a === seenArt) return;
    seenArt = a;
    if (broken && a?.ready) {
      epoch += 1;
      broken = false;
      playing = false;
    }
  });
  // a new loop starts from its poster again
  $effect(() => {
    void loop.id;
    playing = false;
    broken = false;
  });
</script>

<div class="hv" style:--pos={position ?? loop.pos} style:--zoom={zoom ?? 1}>
  <img class="poster" src={epoch ? `${heroPoster(loop.id)}?r=${epoch}` : heroPoster(loop.id)} use:artFallback={art(loop.still)} alt="" decoding="async" />
  {#if motion && !broken}
    <video
      bind:this={video}
      class:on={playing}
      src={epoch ? `${heroVideo(loop.id)}?r=${epoch}` : heroVideo(loop.id)}
      muted
      loop
      playsinline
      preload={active ? "auto" : "none"}
      disablepictureinpicture
      disableremoteplayback
      aria-hidden="true"
      tabindex="-1"
      onplaying={() => (playing = true)}
      onerror={() => (broken = true)}
    ></video>
  {/if}
</div>

<style>
  /* with no art at all (public build, cache not ready) a quiet ember glow stays instead of a black hole */
  .hv { position: absolute; inset: 0; overflow: hidden; background: radial-gradient(ellipse 70% 90% at 68% 30%, color-mix(in srgb, var(--panel-game) 90%, var(--ink-0)) 0%, var(--ink-0) 75%); }
  .poster, video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: var(--pos); transform: scale(var(--zoom)); transform-origin: 0% 40%; }
  video { opacity: 0; transition: opacity 600ms var(--ease); }
  video.on { opacity: 1; }
</style>
