<script lang="ts">
  import { t, tk } from "$lib/i18n";
  // Patch notes (tag filters, newest three open) + version history with roll back / pin (§3.9).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { PatchNote, Release } from "$lib/engine";
  import { bytes, date } from "$lib/format";
  import { onMount } from "svelte";
  import { slide } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";

  let notes = $state<PatchNote[] | null>(null);
  let releases = $state<Release[] | null>(null);
  let open = $state<Set<string>>(new Set());
  let tag = $state<string>("All");
  onMount(async () => {
    [notes, releases] = await Promise.all([engine.patchNotesGet(), engine.releasesGet()]);
    open = new Set(notes.slice(0, 3).map((n) => n.version));
  });
  const tags = ["All", "Feature", "Fix", "Server", "Client", "Balance", "Launcher"];
  const tagLabel = (tg: string) => tk(`pn.tag.${tg.toLowerCase()}`, tg);
  const shown = $derived((notes ?? []).filter((n) => tag === "All" || n.tags.includes(tag as PatchNote["tags"][number])));
  function toggle(v: string) {
    const s = new Set(open);
    if (s.has(v)) s.delete(v);
    else s.add(v);
    open = s;
  }
  const pinned = $derived(app.settings?.pinnedVersion);
  // unread when the page opened (the dots stay for this visit); an expanded note counts as read
  let unread = $state<Set<string> | null>(null);
  $effect(() => {
    if (!notes || !app.seenLoaded) return;
    unread ??= new Set(notes.filter((n) => app.isNew(engine.patchSeenId(n.version), n.date)).map((n) => n.version));
    app.markSeen(shown.filter((n) => open.has(n.version)).map((n) => engine.patchSeenId(n.version)));
  });
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.patchnotes")}</h1>
    </div>
    <div class="toolbar" role="group" aria-label={t("pn.filter")}>
      {#each tags as tg}<button class="chip" aria-pressed={tag === tg} onclick={() => (tag = tg)}>{tagLabel(tg)}</button>{/each}
    </div>
  </header>

  <div class="cols">
    <section class="notes" aria-label={t("news.releases")}>
      {#if !notes}
        {#each [0, 1, 2] as _}<div class="skel note-skel"></div>{/each}
      {/if}
      {#each shown as n (n.version)}
        <article class="note panel" class:open={open.has(n.version)}>
          <button class="nh" aria-expanded={open.has(n.version)} onclick={() => toggle(n.version)}>
            <span class="ver">{n.version}</span>
            <span class="nt"><b>{n.title}{#if unread?.has(n.version)}<span class="dot unread" title={t("common.unreadOne")}></span><span class="sr-only">, {t("common.unreadOne")}</span>{/if}</b><span class="dim">{date(n.date)}</span></span>
            <span class="tags">{#each n.tags as tg}<span class="mini-tag">{tagLabel(tg)}</span>{/each}</span>
            <Icon name={open.has(n.version) ? "chevUp" : "chevDown"} size={16} />
          </button>
          {#if open.has(n.version)}
            <ul transition:slide={{ duration: app.reducedMotion ? 0 : 220 }}>
              {#each n.items as it}<li>{it}</li>{/each}
            </ul>
          {/if}
        </article>
      {/each}
    </section>

    <aside class="hist panel" aria-labelledby="vh">
      <div class="section-head"><h2 class="h-section" id="vh">{t("dlg.versionHistory")}</h2></div>
      {#if pinned}
        <div class="pinned"><Icon name="lock" size={14} />{t("pn.pinned", { v: pinned })}<button class="btn sm" onclick={async () => { await engine.unpinVersion(); if (app.settings) app.settings = { ...app.settings, pinnedVersion: null }; }}>{t("settings.unpin")}</button></div>
      {/if}
      <ol class="tl">
        {#each releases ?? [] as r}
          <li class:cur={r.installed}>
            <span class="node" aria-hidden="true"></span>
            <div class="rl">
              <div class="r1"><b>{r.version}</b>{#if r.installed}<span class="cur-tag">{t("pn.installed")}</span>{/if}<span class="dim num">{t("pn.seq", { n: r.sequence })}</span></div>
              <div class="dim small">{date(r.createdAt)} · {bytes(r.sizeBytes)}</div>
              <p>{r.notes}</p>
              {#if !r.installed && r.version !== app.engine?.targetVersion}
                <button class="btn sm ghost" onclick={() => (app.dialog = { kind: "rollback", version: r.version })}><Icon name="history" size={14} />{t("pn.installThis")}</button>
              {/if}
            </div>
          </li>
        {/each}
      </ol>
    </aside>
  </div>
</div>

<style>
  .cols { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 16px; align-items: start; }
  .notes { display: grid; gap: 8px; }
  .note-skel { height: 64px; }
  .note { overflow: hidden; }
  .nh { display: flex; align-items: center; gap: 16px; width: 100%; padding: 14px 18px; border: 0; background: none; text-align: left; color: var(--text-2); }
  .nh:hover { background: rgba(255, 255, 255, 0.03); }
  .ver { font-family: var(--f-head); font-weight: 700; font-size: 1.1rem; color: var(--text); min-width: 62px; }
  .nt { flex: 1; display: grid; font-size: 0.84rem; }
  .nt .dot { margin-left: 8px; vertical-align: middle; }
  .nt b { font-family: var(--f-head); color: var(--text); font-size: 1rem; font-weight: 700; }
  .tags { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
  .mini-tag { padding: 1px 7px; border-radius: var(--r-xs); background: var(--control); font-size: 0.74rem; font-weight: 600; color: var(--text-2); }
  ul { margin: 0; padding: 2px 22px 18px 114px; display: grid; gap: 6px; }
  li { color: var(--text); font-size: 0.94rem; line-height: 1.5; }
  li::marker { color: var(--text-3); }
  .hist { padding: 16px 18px; }
  .pinned { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 12px; margin-bottom: 10px; border-radius: var(--r-s); background: var(--control); font-size: 0.86rem; color: var(--warn); }
  .tl { list-style: none; margin: 0; padding: 0 0 0 18px; position: relative; display: grid; gap: 14px; }
  .tl::before { content: ""; position: absolute; left: 5px; top: 6px; bottom: 6px; width: 1px; background: var(--line-2); }
  .tl li { position: relative; }
  .node { position: absolute; left: -18px; top: 5px; width: 11px; height: 11px; border-radius: 50%; background: var(--surface); border: 2px solid var(--outline); }
  .cur .node { background: var(--accent); border-color: var(--accent); }
  .r1 { display: flex; align-items: center; gap: 8px; }
  .r1 b { font-family: var(--f-head); color: var(--text); }
  .r1 .dim { margin-left: auto; font-size: 0.78rem; }
  .cur-tag { font-size: 0.72rem; font-weight: 700; text-transform: uppercase; color: var(--ok); }
  .small { font-size: 0.8rem; }
  .rl p { margin: 4px 0 6px; font-size: 0.86rem; color: var(--text-2); }
  @container page (max-width: 760px) { .cols { grid-template-columns: 1fr; } ul { padding-left: 40px; } }
</style>
