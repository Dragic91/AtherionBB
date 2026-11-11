<script lang="ts">
  // Client Screenshots/ folder: newest first, local tags + notes, rename, post to the community feed.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { Screenshot } from "$lib/engine";
  import { ago, bytes } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";

  let shots = $state<Screenshot[] | null>(null);
  let sel = $state<Screenshot | null>(null);
  let tag = $state("all");
  let newTag = $state("");
  let desc = $state("");
  onMount(async () => {
    shots = await engine.screenshotsGet();
    sel = shots[0];
  });
  const allTags = $derived([...new Set((shots ?? []).flatMap((s) => s.tags))].sort());
  const shown = $derived((shots ?? []).filter((s) => tag === "all" || s.tags.includes(tag)));
  async function update(patch: Partial<Pick<Screenshot, "tags" | "note" | "file">>) {
    if (!sel) return;
    shots = await engine.screenshotUpdate(sel.id, patch);
    sel = shots.find((s) => s.id === sel?.id) ?? null;
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Moments from the mountain</div>
      <h1 class="h-display">Screenshots</h1>
      <p>From your game’s Screenshots folder. Tags and notes stay on this PC.</p>
    </div>
    <div class="toolbar">
      <button class="btn" onclick={() => engine.openFolder("screenshots")}><Icon name="folder" size={15} />Open folder</button>
    </div>
  </header>

  <div class="toolbar" role="group" aria-label="Filter by tag">
    <button class="chip" aria-pressed={tag === "all"} onclick={() => (tag = "all")}>All · {shots?.length ?? 0}</button>
    {#each allTags as t}<button class="chip" aria-pressed={tag === t} onclick={() => (tag = t)}><Icon name="tag" size={12} />{t}</button>{/each}
  </div>

  <div class="split">
    <div class="grid">
      {#if !shots}
        {#each [0, 1, 2, 3, 4, 5] as _}<div class="skel tile-skel"></div>{/each}
      {/if}
      {#each shown as s (s.id)}
        <button class="tile" class:on={sel?.id === s.id} onclick={() => (sel = s)} aria-label={`${s.file}${s.note ? `: ${s.note}` : ""}`}>
          <span class="graded img"><img src={`/img/${s.image}-sm.webp`} alt="" loading="lazy" /></span>
          {#if s.posted}<span class="posted"><Icon name="send" size={11} />Posted</span>{/if}
          <span class="cap">{ago(s.takenAt, app.now)}</span>
        </button>
      {/each}
    </div>

    {#if sel}
      <aside class="detail panel">
        <div class="graded big"><img src={`/img/${sel.image}.webp`} alt={sel.note || sel.file} /></div>
        <div class="db">
          <div class="field">
            <label for="fname">File name</label>
            <input id="fname" class="input mono" value={sel.file} onchange={(e) => update({ file: (e.currentTarget as HTMLInputElement).value })} />
          </div>
          <div class="dim small">{bytes(sel.sizeBytes)} · taken {ago(sel.takenAt, app.now)}</div>
          <div class="field">
            <span class="label">Tags</span>
            <div class="tags">
              {#each sel.tags as t}<span class="chip sm">{t}<button class="x" aria-label={`Remove tag ${t}`} onclick={() => update({ tags: sel!.tags.filter((x) => x !== t) })}><Icon name="close" size={11} /></button></span>{/each}
              <form onsubmit={(e) => { e.preventDefault(); if (newTag.trim()) { update({ tags: [...sel!.tags, newTag.trim().toLowerCase()] }); newTag = ""; } }}>
                <label class="sr-only" for="ntag">Add tag</label>
                <input id="ntag" class="input tagin" placeholder="+ tag" bind:value={newTag} />
              </form>
            </div>
          </div>
          <div class="field">
            <label for="note">Private note</label>
            <textarea id="note" class="input ta" rows="2" value={sel.note} onchange={(e) => update({ note: (e.currentTarget as HTMLTextAreaElement).value })}></textarea>
          </div>
          <div class="field">
            <label for="desc">Post to the community feed</label>
            <input id="desc" class="input" placeholder="Say something about this moment…" bind:value={desc} />
          </div>
          <button class="btn gold" disabled={sel.posted} onclick={async () => { shots = await engine.screenshotPost(sel!.id, desc); sel = shots.find((s) => s.id === sel?.id) ?? null; desc = ""; app.toast("success", "Posted to your friends’ feed"); }}><Icon name="send" size={15} />{sel.posted ? "Posted" : "Post"}</button>
        </div>
      </aside>
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 18px; align-items: start; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
  .tile-skel { aspect-ratio: 16/10; border-radius: 10px; }
  .tile { position: relative; padding: 0; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: none; aspect-ratio: 16/10; transition: transform var(--t) var(--ease), border-color var(--t); }
  .tile:hover { transform: translateY(-2px); border-color: var(--line-strong); }
  .tile.on { border-color: var(--gold-300); box-shadow: 0 0 0 1px var(--gold-300), 0 0 24px -6px rgba(255, 160, 70, 0.6); }
  .img { position: absolute; inset: 0; }
  .posted { position: absolute; top: 6px; right: 6px; z-index: 2; display: inline-flex; gap: 4px; align-items: center; padding: 2px 7px; border-radius: 999px; background: rgba(0, 0, 0, 0.7); color: var(--frost-200); font-size: 0.64rem; font-weight: 650; }
  .cap { position: absolute; left: 8px; bottom: 6px; z-index: 2; font-size: 0.7rem; color: var(--text); text-shadow: 0 1px 4px #000; }
  .detail { overflow: hidden; position: sticky; top: 0; }
  .big { aspect-ratio: 16/10; }
  .db { padding: 14px 16px 16px; display: grid; gap: 12px; }
  .small { font-size: 0.74rem; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .chip.sm { height: 24px; padding: 0 4px 0 10px; font-size: 0.74rem; }
  .x { display: grid; place-items: center; width: 18px; height: 18px; border: 0; border-radius: 50%; background: none; color: var(--text-3); padding: 0; }
  .x:hover { background: rgba(255, 255, 255, 0.1); color: var(--text); }
  .tagin { height: 26px; width: 90px; font-size: 0.76rem; padding: 0 8px; }
  .ta { height: auto; padding: 8px 12px; resize: vertical; }
  @container page (max-width: 820px) { .split { grid-template-columns: minmax(0, 1fr) 270px; } .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); } }
</style>
