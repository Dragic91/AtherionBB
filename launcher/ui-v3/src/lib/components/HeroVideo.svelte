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
    const vis = () => {
      visible = document.visibilityState === "visible";
      if (visible) retry("visible");
    };
    const online = () => retry("online");
    document.addEventListener("visibilitychange", vis);
    window.addEventListener("online", online);
    return () => {
      document.removeEventListener("visibilitychange", vis);
      window.removeEventListener("online", online);
    };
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
  // Recovery (audit L5): a loop that failed (art cache / launcher-art layer not there yet on first run, a
  // transient read error) gets a fresh, cache-busted try when the art layer reports ready, when the window
  // becomes visible again, when the network comes back, and on a short backoff (RETRY_MS) without any event.
  // It used to stay on the poster until the loop changed (Home carousel) or the page was left (game page).
  const RETRY_MS = [4000, 15000, 60000];
  let epoch = $state(0);
  let tries = 0;
  function retry(_why: string) {
    if (!broken) return;
    epoch += 1;
    broken = false;
    playing = false;
  }
  let seenArt: unknown = app.clientArt;
  $effect(() => {
    const a = app.clientArt;
    if (a === seenArt) return;
    seenArt = a;
    if (a?.ready) retry("art-ready");
  });
  $effect(() => {
    if (!broken || !motion || tries >= RETRY_MS.length) return;
    const t = setTimeout(() => {
      tries += 1;
      retry("backoff");
    }, RETRY_MS[tries]);
    return () => clearTimeout(t);
  });
  // a new loop starts from its poster again
  $effect(() => {
    void loop.id;
    playing = false;
    broken = false;
    tries = 0;
  });
</script>

<div class="hv" style:--pos={position ?? loop.pos} style:--zoom={zoom ?? 1}>
  <img class="poster" src={epoch ? `${heroPoster(loop.id)}?r=${epoch}` : heroPoster(loop.id)} use:artFallback={art(loop.still)} alt="" decoding="async" />
  {#if motion && !broken}
    <video
      bind:this={video}
      class:on={playing}
      data-epoch={epoch}
      src={epoch ? `${heroVideo(loop.id)}?r=${epoch}` : heroVideo(loop.id)}
      muted
      loop
      playsinline
      preload={active ? "auto" : "none"}
      disablepictureinpicture
      disableremoteplayback
      aria-hidden="true"
      tabindex="-1"
      onplaying={() => {
        playing = true;
        tries = 0;
      }}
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
