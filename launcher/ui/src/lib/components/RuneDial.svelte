<script lang="ts">
  // The vault-door rune dial (Direction B): 24 original runes light with progress; download,
  // verify and apply tint the ring differently; on Ready the inner ring turns 30° and locks.
  import { runes } from "$lib/fake";
  import { play } from "$lib/play.svelte";

  const phaseOf = (i: number) => (i / 24 < 0.7 ? "download" : i / 24 < 0.9 ? "verify" : "apply");
  let lit = $derived(play.state === "Ready" || play.state === "GameRunning" ? 24 : Math.round(play.progress * 24));
</script>

<div class="wrap">
<div class="dial" class:ready={play.state === "Ready"}>
  <svg viewBox="-160 -160 320 320" aria-hidden="true">
    <circle r="150" class="outer" />
    <circle r="118" class="track" />
    <g>
      {#each runes as d, i (i)}
        <g transform="rotate({(i / 24) * 360}) translate(0 -134) scale(1.1) translate(-5 -9)" class="rune {i < lit ? 'lit lit-' + phaseOf(i) : ''}">
          <path {d} />
        </g>
      {/each}
    </g>
    <g class="inner">
      <circle r="96" class="face" />
      {#each Array(12) as _, k (k)}
        <line x1="0" y1="-96" x2="0" y2="-84" transform="rotate({k * 30})" class="notch" />
      {/each}
    </g>
  </svg>
  <div class="center">
    <button class="play state-{play.state}" disabled={play.state === "GameRunning"} onclick={() => play.click()}>
      <span class:small={play.state !== "Ready" && play.state !== "GameRunning"}>{play.label}</span>
    </button>
  </div>
</div>
<div class="status" aria-live="polite">{play.status}</div>
</div>

<style>
  .wrap { display: grid; justify-items: center; gap: 8px; }
  .dial { position: relative; width: 340px; height: 340px; }
  svg { width: 100%; height: 100%; overflow: visible; }
  .outer { fill: none; stroke: var(--bronze); stroke-width: 3; }
  .track { fill: #13171b; stroke: var(--border); stroke-width: 26; }
  .rune path { fill: none; stroke: #4a5560; stroke-width: 1.8; stroke-linecap: round; transition: stroke 220ms ease-out, filter 220ms ease-out; }
  .rune.lit path { stroke: var(--rune); filter: drop-shadow(0 0 4px var(--rune-glow)); }
  .rune.lit-verify path { stroke: var(--rune-glow); }
  .rune.lit-apply path { stroke: var(--bronze-hi); filter: drop-shadow(0 0 4px var(--bronze-hi)); }
  .face { fill: var(--panel); stroke: var(--border); stroke-width: 2; }
  .notch { stroke: var(--bronze); stroke-width: 2; }
  .inner { transform-origin: 0 0; transition: transform 500ms cubic-bezier(0.2, 0.8, 0.2, 1); }
  .dial.ready .inner { transform: rotate(30deg); }
  :global(.reduced) .dial.ready .inner { transform: none; }
  @media (prefers-reduced-motion: reduce) {
    :global(.motion-system) .dial.ready .inner { transform: none; }
  }
  .center { position: absolute; inset: 0; display: grid; place-content: center; justify-items: center; gap: 10px; pointer-events: none; }
  .play {
    pointer-events: auto; width: 150px; height: 150px; border-radius: 50%; cursor: pointer;
    background: radial-gradient(circle at 50% 35%, #2a333b, #161b20); color: var(--rune);
    border: 2px solid var(--bronze); font-family: var(--font-heading); font-weight: 700; letter-spacing: 0.12em;
    font-size: 24px; text-transform: uppercase; box-shadow: inset 0 0 0 6px var(--bg);
    transition: box-shadow 220ms ease-out, transform 120ms ease-out;
  }
  .play.state-Ready { color: var(--text); background: radial-gradient(circle at 50% 35%, #2f8f86, #1a4e4a); box-shadow: inset 0 0 0 6px var(--bg), 0 0 28px rgba(79, 209, 197, 0.55); }
  .play:hover:not(:disabled) { transform: translateY(-1px); }
  .play:disabled { cursor: default; opacity: 0.8; }
  .small { font-size: 13px; letter-spacing: 0.04em; }
  .status { font-size: 13px; color: var(--muted); }
</style>
