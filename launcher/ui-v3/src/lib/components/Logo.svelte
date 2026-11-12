<script lang="ts">
  // Bronzebeard identity, built from the realm's own title lettering in the client
  // (Interface\GLUES\RealmList\RealmTitles\Bronzebeard.blp; client-origin art, D-032: private builds only).
  // - "glyph": the "B" cropped from that lettering: the app mark top-left (Battle.net logo slot).
  // - "mark":  the same "B" on a round dark badge: favourites, presence, version card (Battle.net game icons).
  // - "title": the full title lettering. "lockup": title + the "Warcraft Reborn" caps line.
  // Without the art (public build, or the runtime cache not ready yet) every variant falls back to our restrained
  // vector mark (a flat orange tile with a geometric "B", same as static/favicon.svg) or a plain Montserrat wordmark,
  // so a slot never shows a broken image. Original fallback work; no clip art, no Blizzard marks.
  import { art } from "$lib/art";
  import { app } from "$lib/app.svelte";

  let {
    variant = "lockup",
    size = 32,
    align = "start",
  }: { variant?: "glyph" | "mark" | "title" | "lockup"; size?: number; align?: "start" | "center" } = $props();

  // retry once the runtime art cache reports ready (first run extracts it in the background)
  const q = $derived(app.clientArt?.ready ? "?ready" : "");
  const titleSrc = $derived(`${art("realm-title-bronzebeard")}${q}`);
  const markSrc = $derived(`${art("realm-title-mark")}${q}`);
  let titleFailed = $state(false);
  let markFailed = $state(false);
  $effect(() => {
    void q;
    titleFailed = false;
    markFailed = false;
  });
</script>

{#snippet tile(s: number)}
  <svg class="tile" width={s} height={s} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <rect width="32" height="32" rx="7" class="tile-bg" />
    <path class="tile-b" fill-rule="evenodd" d="M8.5 6.5h9.6c4 0 6.4 2.1 6.4 5.3 0 2-1 3.5-2.8 4.2 2.4.7 3.8 2.5 3.8 5 0 3.2-2.5 5.5-6.7 5.5H8.5Zm4.3 3.6v4.6h4.5c1.7 0 2.6-.8 2.6-2.3s-.9-2.3-2.6-2.3Zm0 8.1v4.7h5c1.9 0 2.9-.9 2.9-2.4 0-1.4-1-2.3-2.9-2.3Z" />
  </svg>
{/snippet}

{#snippet glyphImg(h: number)}
  <img class="glyph-img" src={markSrc} alt="" height={h} style:--h={`${h}px`} onerror={() => (markFailed = true)} draggable="false" />
{/snippet}

{#snippet title(h: number)}
  {#if !titleFailed}
    <img class="title-img" src={titleSrc} alt="" height={h} style:--h={`${h}px`} onerror={() => (titleFailed = true)} draggable="false" />
  {:else}
    <span class="title-txt" style:--h={`${h}px`}>Bronzebeard</span>
  {/if}
{/snippet}

{#if variant === "glyph"}
  {#if markFailed}{@render tile(size)}{:else}<span class="glyph" style:--s={`${size}px`}>{@render glyphImg(size)}</span>{/if}
{:else if variant === "mark"}
  {#if markFailed}{@render tile(size)}{:else}<span class="badge" style:--s={`${size}px`}>{@render glyphImg(Math.round(size * 0.6))}</span>{/if}
{:else if variant === "title"}
  <span class="title" role="img" aria-label="Bronzebeard">{@render title(size)}</span>
{:else}
  <span class="lockup" class:center={align === "center"} style:--s={`${size}px`} role="img" aria-label="Bronzebeard, Warcraft Reborn">
    {@render title(size)}
    <span class="sub">Warcraft Reborn</span>
  </span>
{/if}

<style>
  .tile { display: block; flex: none; }
  .tile-bg { fill: var(--brand); }
  .tile-b { fill: var(--brand-on); }
  .glyph { display: inline-grid; place-items: center; height: var(--s); flex: none; line-height: 0; }
  .glyph-img { display: block; height: var(--h); width: auto; max-width: none; user-select: none; filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.5)); }
  .badge {
    display: inline-grid;
    place-items: center;
    width: var(--s);
    height: var(--s);
    flex: none;
    border-radius: 50%;
    background: radial-gradient(circle at 50% 30%, #2c2f37 0%, #16181e 72%);
    box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.16), 0 1px 2px rgba(0, 0, 0, 0.4);
    line-height: 0;
  }
  .title { display: inline-flex; align-items: center; line-height: 0; }
  .title-img { display: block; height: var(--h); width: auto; max-width: none; filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.45)); user-select: none; }
  .title-txt {
    display: block;
    font-family: var(--f-head);
    font-weight: 700;
    font-size: calc(var(--h) * 0.86);
    line-height: 1;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #fff;
    white-space: nowrap;
  }
  .lockup { display: inline-grid; justify-items: start; gap: calc(var(--s) * 0.18); }
  .lockup.center { justify-items: center; }
  .sub {
    font-family: var(--f-head);
    font-weight: 600;
    font-size: max(10px, calc(var(--s) * 0.24));
    letter-spacing: 0.34em;
    text-transform: uppercase;
    color: rgba(255, 255, 255, 0.84);
    padding-left: 0.12em;
    line-height: 1;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.6);
  }
  .lockup.center .sub { padding-left: 0.34em; /* optically re-centre the tracked caps */ }
</style>
