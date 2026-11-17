<script lang="ts">
  import { newsCategory } from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  import { art, artFallback } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { NewsCategory } from "$lib/engine";
  import { date, shortDate } from "$lib/format";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Markdown from "$lib/components/Markdown.svelte";

  let cat = $state<NewsCategory | "all">("all");
  const list = $derived((app.news ?? []).filter((n) => cat === "all" || n.category === cat));
  const current = $derived(app.news?.find((n) => n.id === app.newsId) ?? list[0] ?? null);
  
  // unread when the page opened (the dots stay for this visit); the article on screen counts as read
  let unread = $state<Set<string> | null>(null);
  $effect(() => {
    if (!app.seenLoaded || !app.news) return;
    unread ??= new Set(app.news.filter((n) => app.isNew(engine.newsSeenId(n.id), n.date)).map((n) => n.id));
    if (current) app.markSeen([engine.newsSeenId(current.id)]);
  });
</script>

<div class="page news">
  <header class="page-head">
    <div>
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.news")}</h1>
    </div>
    <div class="toolbar" role="group" aria-label={t("news.filter")}>
      {#each [["all", t("browse.ownAll")], ["release", t("news.releases")], ["maintenance", t("news.cat.maintenance")], ["news", t("news.cat.news")]] as const as [v, l]}
        <button class="chip" aria-pressed={cat === v} onclick={() => (cat = v)}>{l}</button>
      {/each}
    </div>
  </header>

  <div class="split">
    <nav class="list panel" aria-label={t("news.articles")}>
      {#if !app.news}
        {#each [0, 1, 2, 3, 4] as _}<div class="skel item-skel"></div>{/each}
      {:else}
        {#each list as n (n.id)}
          <button class="item" class:on={current?.id === n.id} aria-current={current?.id === n.id} onclick={() => (app.newsId = n.id)}>
            <span class="thumb"><img src={art(n.image, true)} use:artFallback alt="" loading="lazy" /></span>
            <span class="it">
              <span class="meta"><span class="tag {n.category}">{newsCategory(n.category)}</span><time class="num">{shortDate(n.date)}</time>{#if unread?.has(n.id)}<span class="dot unread" title={t("common.unreadOne")}></span><span class="sr-only">{t("common.unreadOne")}</span>{/if}</span>
              <b>{n.title}</b>
            </span>
          </button>
        {/each}
      {/if}
    </nav>

    {#if current}
      {#key current.id}
        <article class="article panel" in:fade={{ duration: 260 }}>
          <div class="cover"><img src={art(current.image)} use:artFallback alt="" /></div>
          <div class="ab">
            <div class="meta"><span class="tag {current.category}">{newsCategory(current.category)}</span><time>{date(current.date)}</time></div>
            <h2 class="h-display">{current.title}</h2>
            <p class="lede">{current.summary}</p>
            <hr class="rule" />
            <Markdown source={current.body.replace(/^# .*\n+/, "")} />
            <div class="actions">
              <button class="btn sm" onclick={() => app.go("patchnotes")}><Icon name="scroll" size={14} />{t("page.patchnotes")}</button>
              {#if current.url}<button class="btn sm ghost"><Icon name="external" size={14} />{t("news.openBrowser")}</button>{/if}
            </div>
          </div>
        </article>
      {/key}
    {:else if app.news}
      <div class="empty panel"><Icon name="news" size={28} />{t("news.empty")}</div>
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: 16px; align-items: start; }
  .list { padding: 6px 0; display: grid; position: sticky; top: 0; }
  .item-skel { height: 64px; margin: 4px 8px; }
  .item { display: flex; gap: 12px; align-items: center; padding: 10px 12px; border: 0; background: none; text-align: left; color: var(--text-2); }
  .item:hover { background: rgba(255, 255, 255, 0.04); }
  .item.on { background: var(--control); box-shadow: inset 3px 0 0 var(--accent); }
  .item.on .meta { color: var(--text-2); }
  .thumb { width: 72px; height: 48px; border-radius: var(--r-xs); flex: none; overflow: hidden; }
  .thumb img { width: 100%; height: 100%; object-fit: cover; }
  .it { display: grid; gap: 3px; min-width: 0; }
  .it b { font-family: var(--f-head); font-size: 0.9rem; color: var(--text); font-weight: 700; line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .meta { display: flex; align-items: center; gap: 8px; font-size: 0.8rem; color: var(--text-3); }
  .meta .tag { font-size: 0.72rem; }
  .article { overflow: hidden; }
  .cover { height: 250px; overflow: hidden; }
  .cover img { width: 100%; height: 100%; object-fit: cover; }
  .ab { padding: 22px 32px 30px; }
  h2 { margin: 6px 0 6px; font-size: 1.8rem; font-weight: 700; }
  .lede { font-size: 1.08rem; margin: 0 0 16px; color: var(--text-2); }
  .actions { display: flex; gap: 8px; margin-top: 18px; }
  @container page (max-width: 760px) { .split { grid-template-columns: 220px minmax(0, 1fr); } .thumb { display: none; } .ab { padding: 18px 22px 22px; } .cover { height: 190px; } }
</style>
