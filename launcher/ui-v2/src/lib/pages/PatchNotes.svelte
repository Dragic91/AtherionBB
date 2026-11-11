<script lang="ts">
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
  const shown = $derived((notes ?? []).filter((n) => tag === "All" || n.tags.includes(tag as PatchNote["tags"][number])));
  function toggle(v: string) {
    const s = new Set(open);
    if (s.has(v)) s.delete(v);
    else s.add(v);
    open = s;
  }
  const pinned = $derived(app.settings?.pinnedVersion);
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Every change, signed and kept</div>
      <h1 class="h-display">Patch Notes</h1>
    </div>
    <div class="toolbar" role="group" aria-label="Filter by tag">
      {#each tags as t}<button class="chip" aria-pressed={tag === t} onclick={() => (tag = t)}>{t}</button>{/each}
    </div>
  </header>

  <div class="cols">
    <section class="notes" aria-label="Releases">
      {#if !notes}
        {#each [0, 1, 2] as _}<div class="skel note-skel"></div>{/each}
      {/if}
      {#each shown as n (n.version)}
        <article class="note panel" class:open={open.has(n.version)}>
          <button class="nh" aria-expanded={open.has(n.version)} onclick={() => toggle(n.version)}>
            <span class="ver">{n.version}</span>
            <span class="nt"><b>{n.title}</b><span class="dim">{date(n.date)}</span></span>
            <span class="tags">{#each n.tags as t}<span class="mini-tag">{t}</span>{/each}</span>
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

    <aside class="hist panel ornate" aria-labelledby="vh">
      <div class="section-head"><h2 class="h-section" id="vh">Version history</h2><div class="rule-flex"></div></div>
      {#if pinned}
        <div class="pinned"><Icon name="lock" size={14} />Pinned to {pinned}. Auto-update is off.<button class="btn sm" onclick={async () => { await engine.unpinVersion(); if (app.settings) app.settings = { ...app.settings, pinnedVersion: null }; }}>Unpin</button></div>
      {/if}
      <ol class="tl">
        {#each releases ?? [] as r}
          <li class:cur={r.installed}>
            <span class="node" aria-hidden="true"></span>
            <div class="rl">
              <div class="r1"><b>{r.version}</b>{#if r.installed}<span class="cur-tag">installed</span>{/if}<span class="dim num">seq {r.sequence}</span></div>
              <div class="dim small">{date(r.createdAt)} · {bytes(r.sizeBytes)}</div>
              <p>{r.notes}</p>
              {#if !r.installed && r.version !== app.engine?.targetVersion}
                <button class="btn sm ghost" onclick={() => (app.dialog = { kind: "rollback", version: r.version })}><Icon name="history" size={14} />Install this version</button>
              {/if}
            </div>
          </li>
        {/each}
      </ol>
    </aside>
  </div>
</div>

<style>
  .cols { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 18px; align-items: start; }
  .notes { display: grid; gap: 10px; }
  .note-skel { height: 64px; border-radius: var(--radius-l); }
  .note { overflow: hidden; }
  .note.open { border-color: var(--line-strong); }
  .nh { display: flex; align-items: center; gap: 16px; width: 100%; padding: 14px 18px; border: 0; background: none; text-align: left; color: var(--text-2); }
  .nh:hover { background: rgba(255, 220, 160, 0.04); }
  .ver { font-family: var(--f-display); font-weight: 800; font-size: 1.15rem; color: var(--gold-200); min-width: 62px; }
  .nt { flex: 1; display: grid; font-size: 0.78rem; }
  .nt b { color: var(--text); font-size: 0.98rem; font-weight: 650; }
  .tags { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
  .mini-tag { padding: 2px 7px; border-radius: 999px; border: 1px solid var(--line); font-size: 0.66rem; font-weight: 650; color: var(--text-2); }
  ul { margin: 0; padding: 4px 22px 18px 96px; display: grid; gap: 8px; list-style: none; }
  li { position: relative; color: var(--text); font-size: 0.88rem; line-height: 1.5; }
  ul li::before { content: ""; position: absolute; left: -16px; top: 0.6em; width: 6px; height: 6px; transform: rotate(45deg); background: var(--gold-400); }
  .hist { padding: 16px 18px; }
  .pinned { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px; border-radius: 8px; background: rgba(240, 192, 79, 0.1); border: 1px solid rgba(240, 192, 79, 0.3); color: #fbe7b5; font-size: 0.8rem; margin-bottom: 12px; }
  .tl { list-style: none; margin: 0; padding: 0 0 0 18px; position: relative; }
  .tl::before { content: ""; position: absolute; left: 5px; top: 6px; bottom: 6px; width: 1px; background: linear-gradient(180deg, var(--gold-400), transparent); }
  .tl li { position: relative; padding-bottom: 16px; }
  .node { position: absolute; left: -18px; top: 5px; width: 11px; height: 11px; transform: rotate(45deg); background: var(--ink-2); border: 1.5px solid var(--gold-400); }
  .cur .node { background: var(--gold-300); box-shadow: 0 0 10px rgba(255, 170, 80, 0.8); }
  .r1 { display: flex; align-items: center; gap: 8px; }
  .r1 b { font-family: var(--f-display); color: var(--gold-50); }
  .r1 .num { margin-left: auto; font-size: 0.7rem; }
  .cur-tag { font-size: 0.6rem; font-weight: 800; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ok); border: 1px solid rgba(127, 207, 142, 0.4); padding: 0 5px; border-radius: 3px; }
  .small { font-size: 0.72rem; }
  .rl p { margin: 4px 0 6px; font-size: 0.8rem; color: var(--text-2); }
  @container page (max-width: 820px) { .cols { grid-template-columns: 1fr; } ul { padding-left: 40px; } .tags { display: none; } }
</style>
