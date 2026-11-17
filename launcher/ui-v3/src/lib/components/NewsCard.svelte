<script lang="ts">
  import { newsCategory } from "$lib/i18n/engine-text";
  // Battle.net-style content card: image on top, then a small caps category and a bold two-line title.
  import { art, artFallback } from "$lib/art";
  import type { NewsItem } from "$lib/engine";
  import { shortDate } from "$lib/format";
  let { item, onopen, size = "md", tinted = false }: { item: NewsItem; onopen: () => void; size?: "md" | "lg"; tinted?: boolean } = $props();
  const cat = $derived(newsCategory(item.category));
</script>

<button class="card {size}" class:tinted onclick={onopen}>
  <span class="art"><img src={art(item.image, true)} use:artFallback alt="" loading="lazy" decoding="async" /></span>
  <span class="txt">
    <span class="cat">{cat}<span class="date num">{shortDate(item.date)}</span></span>
    <span class="title">{item.title}</span>
    {#if size === "md"}<span class="sum">{item.summary}</span>{/if}
  </span>
</button>

<style>
  .card { display: flex; flex-direction: column; min-width: 0; padding: 0; border: 1px solid rgba(140, 96, 63, 0.35); border-radius: var(--r-l); overflow: hidden; background: linear-gradient(var(--surface-2), var(--surface)); box-shadow: 0 10px 22px rgba(0, 0, 0, 0.3); text-align: left; color: var(--text); transition: border-color var(--t), box-shadow var(--t), transform var(--t) var(--ease); }
  .card:active { transform: translateY(1px); }
  .card:hover { transform: translateY(-2px); border-color: rgba(194, 138, 93, 0.65); box-shadow: 0 14px 28px rgba(0, 0, 0, 0.4); }
  .card.tinted { background: linear-gradient(var(--tint-card), var(--tint-hero)); }
  .art { display: block; height: 118px; overflow: hidden; background: var(--surface); }
  .lg .art { height: 172px; }
  .art img { width: 100%; height: 100%; object-fit: cover; transition: transform var(--t-slow) var(--ease); }
  .card:hover .art img { transform: scale(1.03); }
  .txt { display: grid; gap: 6px; padding: 14px 16px 18px; }
  .lg .txt { padding: 18px 22px 24px; }
  .cat { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-family: var(--f-head); font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-2); }
  .date { font-family: var(--f-ui); font-size: 0.8rem; font-weight: 400; letter-spacing: 0; text-transform: none; color: var(--text-3); }
  .tinted .date { color: color-mix(in srgb, var(--text-2) 88%, var(--tint-card)); }
  .title { font-family: var(--f-head); font-size: 0.98rem; font-weight: 700; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .lg .title { font-size: 0.96rem; }
  .sum { font-size: 0.86rem; color: var(--text-2); line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
</style>
