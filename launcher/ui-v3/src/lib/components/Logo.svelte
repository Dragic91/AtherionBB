<script lang="ts">
  // Atherion identity: the owner's own logo art (repo brand/atherion/, owner-supplied crest + "Atherion WoW" emblem;
  // not client art, so it ships in the app as static/brand/*.webp, byte-identical to brand/atherion/web/ — checked by
  // scripts/strip-client-art.mjs and the src-tauri bundle test).
  // - "glyph":  the crest, the app mark top-left (Battle.net logo slot).
  // - "mark":   the crest on a round dark badge: favourites, presence, version card (Battle.net game icons).
  // - "title":  the "ATHERION" wordmark set in Montserrat (compact text slots).
  // - "lockup": crest + "ATHERION" + the "Warcraft Reborn" caps line.
  // - "emblem": the full "Atherion WoW" emblem (login screen, home hero); `size` is its height in px.
  let {
    variant = "lockup",
    size = 32,
    align = "start",
  }: { variant?: "glyph" | "mark" | "title" | "lockup" | "emblem"; size?: number; align?: "start" | "center" } = $props();

  const crest = (px: number) => (px <= 48 ? "/brand/atherion-crest-64.webp" : px <= 96 ? "/brand/atherion-crest-128.webp" : "/brand/atherion-crest-256.webp");
  const crestSet = (px: number) => `${crest(px)} 1x, ${crest(px * 2)} 2x`;
</script>

{#snippet crestImg(s: number)}
  <img class="crest" src={crest(s)} srcset={crestSet(s)} alt="" width={s} height={s} draggable="false" />
{/snippet}

{#snippet word(h: number)}
  <span class="title-txt" style:--h={`${h}px`}>Atherion</span>
{/snippet}

{#if variant === "glyph"}
  <span class="glyph" style:--s={`${size}px`}>{@render crestImg(size)}</span>
{:else if variant === "mark"}
  <span class="badge" style:--s={`${size}px`}>{@render crestImg(Math.round(size * 0.86))}</span>
{:else if variant === "title"}
  <span class="title" role="img" aria-label="Atherion">{@render word(size)}</span>
{:else if variant === "emblem"}
  <img
    class="emblem"
    class:center={align === "center"}
    src={size <= 160 ? "/brand/atherion-emblem-480.webp" : "/brand/atherion-emblem-960.webp"}
    srcset="/brand/atherion-emblem-480.webp 480w, /brand/atherion-emblem-960.webp 960w"
    sizes={`${Math.round(size * 1.546)}px`}
    alt="Atherion WoW"
    height={size}
    width={Math.round(size * 1.546)}
    style:--h={`${size}px`}
    draggable="false"
  />
{:else}
  <span class="lockup" class:center={align === "center"} style:--s={`${size}px`} role="img" aria-label="Atherion, Warcraft Reborn">
    {@render crestImg(Math.round(size * 1.5))}
    <span class="words">
      {@render word(size * 0.8)}
      <span class="sub">Warcraft Reborn</span>
    </span>
  </span>
{/if}

<style>
  .crest { display: block; flex: none; user-select: none; filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.55)); }
  .glyph { display: inline-grid; place-items: center; width: var(--s); height: var(--s); flex: none; line-height: 0; }
  .badge {
    display: inline-grid;
    place-items: center;
    width: var(--s);
    height: var(--s);
    flex: none;
    border-radius: 50%;
    background: radial-gradient(circle at 50% 30%, #2c2a27 0%, #15130f 72%);
    box-shadow: inset 0 0 0 1px rgba(255, 210, 140, 0.18), 0 1px 2px rgba(0, 0, 0, 0.4);
    line-height: 0;
  }
  .title { display: inline-flex; align-items: center; line-height: 0; }
  .title-txt {
    display: block;
    font-family: var(--f-head);
    font-weight: 700;
    font-size: calc(var(--h) * 0.86);
    line-height: 1;
    letter-spacing: 0.16em;
    margin-right: -0.16em;
    text-transform: uppercase;
    color: #fff;
    white-space: nowrap;
  }
  .emblem { display: block; height: var(--h); width: auto; max-width: 100%; object-fit: contain; user-select: none; filter: drop-shadow(0 8px 20px rgba(0, 0, 0, 0.55)); }
  .emblem.center { margin-inline: auto; }
  .lockup { display: inline-flex; align-items: center; gap: calc(var(--s) * 0.32); }
  .lockup.center { justify-content: center; }
  .words { display: grid; justify-items: start; gap: calc(var(--s) * 0.2); }
  .sub {
    font-family: var(--f-head);
    font-weight: 600;
    font-size: max(9px, calc(var(--s) * 0.26));
    letter-spacing: 0.34em;
    text-transform: uppercase;
    color: #f0c46a;
    padding-top: calc(var(--s) * 0.14);
    border-top: 1px solid rgba(240, 196, 106, 0.45);
    line-height: 1;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.6);
  }
</style>
