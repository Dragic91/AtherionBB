<script lang="ts">
  import type { NewsItem } from "$lib/fake";
  let { items }: { items: NewsItem[] } = $props();
</script>

<section class="tablets" aria-label="News">
  {#each items as n (n.id)}
    <article class="tablet cat-{n.category}" tabindex="-1">
      <div class="meta">{n.date} · {n.category}</div>
      <h3>{n.title}</h3>
      <p>{n.body}</p>
    </article>
  {/each}
</section>

<style>
  .tablets { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; width: 100%; }
  .tablet {
    padding: 14px; border: 1px solid #3e4952; border-top: 2px solid var(--bronze); border-radius: 8px;
    background: linear-gradient(180deg, #232a31, #1a1f24); transition: transform 160ms ease-out, box-shadow 160ms ease-out;
  }
  .tablet:hover { transform: translateY(-2px); box-shadow: 0 8px 18px rgba(0, 0, 0, 0.45); }
  .cat-maintenance { border-top-color: var(--warn); }
  h3 { font-family: var(--font-heading); font-size: 15px; margin: 6px 0; color: var(--bronze); }
  p { margin: 0; font-size: 13px; line-height: 1.45; color: var(--text-2); }
  .meta { font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); }
</style>
