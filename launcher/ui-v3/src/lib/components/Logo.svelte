<script lang="ts">
  // Bronzebeard identity: a flat mark (two peaks in a bronze disc) + a plain wordmark set in the display sans.
  // Original work; no ornament, no gradients, no Blizzard marks.
  let {
    variant = "lockup",
    size = 32,
    tone = "bronze",
  }: { variant?: "mark" | "wordmark" | "lockup"; size?: number; tone?: "bronze" | "mono" } = $props();
</script>

{#snippet mark(s: number)}
  <svg class="mark {tone}" width={s} height={s} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <circle cx="16" cy="16" r="16" class="disc" />
    <path class="peaks" d="M5.5 22.5 12.6 10.2l4.1 7 2.4-3.9 7.4 9.2H5.5Z" />
    <path class="snow" d="m12.6 10.2-2.3 4 1.4-.6.9 1.2.9-1.2 1.2.5-2.1-3.9Z" />
  </svg>
{/snippet}

{#if variant === "mark"}
  {@render mark(size)}
{:else if variant === "wordmark"}
  <span class="wm" style:--s={`${size}px`}>
    {@render mark(size)}
    <span class="wm-t">Bronzebeard</span>
  </span>
{:else}
  <span class="lockup" style:--s={`${size}px`} role="img" aria-label="Bronzebeard, Warcraft Reborn">
    {@render mark(size)}
    <span class="lk-t">
      <span class="lk-name">Bronzebeard</span>
      <span class="lk-sub">Warcraft Reborn</span>
    </span>
  </span>
{/if}

<style>
  .mark { display: block; flex: none; }
  .disc { fill: var(--brand); }
  .peaks { fill: var(--brand-on); }
  .snow { fill: var(--brand); opacity: 0.55; }
  .mono .disc { fill: currentColor; }
  .mono .peaks { fill: var(--bg); }
  .mono .snow { fill: currentColor; }
  .wm { display: inline-flex; align-items: center; gap: calc(var(--s) * 0.32); }
  .wm-t {
    font-family: var(--f-head);
    font-weight: 800;
    font-size: calc(var(--s) * 0.56);
    letter-spacing: 0.01em;
    color: var(--text);
    line-height: 1;
  }
  .lockup { display: inline-flex; align-items: center; gap: calc(var(--s) * 0.3); }
  .lk-t { display: grid; gap: calc(var(--s) * 0.08); }
  .lk-name {
    font-family: var(--f-head);
    font-weight: 800;
    font-size: calc(var(--s) * 0.62);
    line-height: 0.95;
    letter-spacing: -0.005em;
    color: #fff;
  }
  .lk-sub {
    font-family: var(--f-head);
    font-weight: 700;
    font-size: calc(var(--s) * 0.205);
    letter-spacing: 0.2em;
    text-transform: uppercase;
    color: rgba(255, 255, 255, 0.78);
    padding-left: 0.1em;
  }
</style>
