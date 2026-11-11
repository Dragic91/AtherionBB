<script lang="ts">
  // Renders the sanitised Markdown subset as Svelte text nodes (no {@html}, strict-CSP safe).
  import * as engine from "$lib/engine";
  import { parse, type Inline } from "$lib/md";
  let { source }: { source: string } = $props();
  const blocks = $derived(parse(source));
</script>

{#snippet inl(parts: Inline[])}
  {#each parts as p}
    {#if p.t === "strong"}<strong>{p.v}</strong>{:else if p.t === "em"}<em>{p.v}</em>{:else if p.t === "link"}<a href={p.href} onclick={(e) => { e.preventDefault(); engine.openExternal(p.href); }}>{p.v}</a>{:else}{p.v}{/if}
  {/each}
{/snippet}

<div class="md">
  {#each blocks as b}
    {#if b.t === "h1"}<h3 class="mh1">{@render inl(b.c)}</h3>
    {:else if b.t === "h2"}<h4 class="mh2">{@render inl(b.c)}</h4>
    {:else if b.t === "h3"}<h5 class="mh3">{@render inl(b.c)}</h5>
    {:else if b.t === "p"}<p>{@render inl(b.c)}</p>
    {:else if b.t === "ul"}<ul>{#each b.items as it}<li>{@render inl(it)}</li>{/each}</ul>
    {/if}
  {/each}
</div>

<style>
  .md { color: var(--text-2); font-size: 0.98rem; line-height: 1.65; user-select: text; }
  .mh1 { font-family: var(--f-head); font-weight: 800; font-size: 1.36rem; color: var(--text); margin: 20px 0 8px; }
  .mh2 { font-family: var(--f-head); font-weight: 700; font-size: 1.08rem; color: var(--text); margin: 18px 0 6px; }
  .mh3 { font-family: var(--f-head); font-weight: 700; color: var(--text); margin: 12px 0 4px; font-size: 0.98rem; }
  p { margin: 8px 0; }
  ul { margin: 8px 0; padding-left: 20px; display: grid; gap: 4px; }
  li::marker { color: var(--text-3); }
  strong { color: var(--text); font-weight: 700; }
  em { font-style: italic; color: var(--text); }
  a { color: var(--link); text-underline-offset: 3px; }
  a:hover { color: #fff; }
</style>
