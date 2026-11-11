<script lang="ts">
  import type { NewsItem } from "$lib/engine";
  import { shortDate } from "$lib/format";
  let { item, onopen, size = "md" }: { item: NewsItem; onopen: () => void; size?: "md" | "lg" } = $props();
</script>

<button class="card {size}" onclick={onopen}>
  <div class="art graded"><img src={`/img/${item.image}-sm.webp`} alt="" loading="lazy" decoding="async" /></div>
  <span class="tag {item.category}">{item.category === "release" ? "Release" : item.category === "maintenance" ? "Maintenance" : "News"}</span>
  <div class="txt">
    <time class="num">{shortDate(item.date)}</time>
    <h3>{item.title}</h3>
    <p>{item.summary}</p>
  </div>
</button>

<style>
  .card {
    position: relative;
    display: flex;
    flex-direction: column;
    padding: 0;
    border-radius: var(--radius-l);
    overflow: hidden;
    border: 1px solid var(--line);
    background: rgba(9, 8, 7, 0.72);
    text-align: left;
    color: inherit;
    box-shadow: var(--shadow-1);
    transition: transform var(--t) var(--ease), border-color var(--t), box-shadow var(--t);
    min-width: 0;
  }
  .card:hover { transform: translateY(-3px); border-color: var(--line-strong); box-shadow: 0 18px 40px -16px rgba(0, 0, 0, 0.9), 0 0 30px -12px rgba(255, 150, 60, 0.45); }
  .art { height: 118px; flex: none; }
  .lg .art { height: 170px; }
  .art img { transition: transform 1.2s var(--ease); }
  .card:hover .art img { transform: scale(1.06); }
  .art::after { background: linear-gradient(180deg, transparent 40%, rgba(9, 8, 7, 0.95)); }
  .tag { position: absolute; top: 10px; left: 10px; z-index: 2; }
  .txt { padding: 2px 14px 14px; margin-top: -18px; position: relative; z-index: 2; display: grid; gap: 4px; }
  time { font-size: 0.7rem; color: var(--gold-300); letter-spacing: 0.08em; text-transform: uppercase; font-weight: 650; }
  h3 { margin: 0; font-family: var(--f-display); font-weight: 700; font-size: 0.9rem; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--gold-50); letter-spacing: 0.01em; }
  p { margin: 0; font-size: 0.8rem; color: var(--text-2); line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
</style>
