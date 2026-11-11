<script lang="ts">
  import { app } from "$lib/app.svelte";
  import type { NewsCategory } from "$lib/engine";
  import { date, shortDate } from "$lib/format";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Markdown from "$lib/components/Markdown.svelte";

  let cat = $state<NewsCategory | "all">("all");
  const list = $derived((app.news ?? []).filter((n) => cat === "all" || n.category === cat));
  const current = $derived(app.news?.find((n) => n.id === app.newsId) ?? list[0] ?? null);
  const label = { release: "Release", maintenance: "Maintenance", news: "News" };
</script>

<div class="page news">
  <header class="page-head">
    <div>
      <div class="eyebrow">Chronicles of the mountain</div>
      <h1 class="h-display">News</h1>
    </div>
    <div class="toolbar" role="group" aria-label="Filter news">
      {#each [["all", "All"], ["release", "Releases"], ["maintenance", "Maintenance"], ["news", "News"]] as const as [v, l]}
        <button class="chip" aria-pressed={cat === v} onclick={() => (cat = v)}>{l}</button>
      {/each}
    </div>
  </header>

  <div class="split">
    <nav class="list panel" aria-label="Articles">
      {#if !app.news}
        {#each [0, 1, 2, 3, 4] as _}<div class="skel item-skel"></div>{/each}
      {:else}
        {#each list as n (n.id)}
          <button class="item" class:on={current?.id === n.id} aria-current={current?.id === n.id} onclick={() => (app.newsId = n.id)}>
            <span class="thumb graded"><img src={`/img/${n.image}-sm.webp`} alt="" loading="lazy" /></span>
            <span class="it">
              <span class="meta"><span class="tag {n.category}">{label[n.category]}</span><time class="num">{shortDate(n.date)}</time></span>
              <b>{n.title}</b>
            </span>
          </button>
        {/each}
      {/if}
    </nav>

    {#if current}
      {#key current.id}
        <article class="article panel ornate" in:fade={{ duration: 260 }}>
          <div class="cover graded"><img src={`/img/${current.image}.webp`} alt="" /></div>
          <div class="ab">
            <div class="meta"><span class="tag {current.category}">{label[current.category]}</span><time>{date(current.date)}</time></div>
            <h2 class="h-display">{current.title}</h2>
            <p class="lede serif-tag">{current.summary}</p>
            <hr class="rule" />
            <Markdown source={current.body.replace(/^# .*\n+/, "")} />
            <div class="actions">
              <button class="btn sm" onclick={() => app.go("patchnotes")}><Icon name="scroll" size={14} />Patch notes</button>
              {#if current.url}<button class="btn sm ghost"><Icon name="external" size={14} />Open in browser</button>{/if}
            </div>
          </div>
        </article>
      {/key}
    {:else if app.news}
      <div class="empty panel"><Icon name="news" size={28} />No articles in this category yet.</div>
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 18px; align-items: start; }
  .list { padding: 8px; display: grid; gap: 4px; position: sticky; top: 0; }
  .item-skel { height: 64px; }
  .item { display: flex; gap: 12px; align-items: center; padding: 8px; border: 1px solid transparent; border-radius: 10px; background: none; text-align: left; color: var(--text-2); }
  .item:hover { background: rgba(255, 220, 160, 0.05); }
  .item.on { background: linear-gradient(90deg, rgba(255, 180, 90, 0.14), rgba(255, 180, 90, 0.02)); border-color: var(--line-strong); }
  .thumb { width: 72px; height: 52px; border-radius: 7px; flex: none; }
  .it { display: grid; gap: 4px; min-width: 0; }
  .it b { font-size: 0.84rem; color: var(--text); font-weight: 600; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .meta { display: flex; align-items: center; gap: 8px; font-size: 0.72rem; color: var(--text-3); }
  .meta .tag { padding: 2px 6px; font-size: 0.58rem; }
  .article { overflow: hidden; }
  .cover { height: 240px; }
  .cover::after { background: linear-gradient(180deg, transparent 30%, rgba(9, 8, 7, 0.98)); }
  .ab { padding: 0 32px 28px; margin-top: -70px; position: relative; z-index: 2; }
  h2 { margin: 10px 0 6px; font-size: clamp(1.45rem, 3.4cqi, 2.1rem); }
  .lede { font-size: 1.2rem; margin: 0 0 16px; color: #e3d4bb; }
  .actions { display: flex; gap: 8px; margin-top: 18px; }
  @container page (max-width: 760px) { .split { grid-template-columns: 210px minmax(0, 1fr); } .thumb { display: none; } .ab { padding: 0 22px 22px; } .cover { height: 190px; } }
</style>
