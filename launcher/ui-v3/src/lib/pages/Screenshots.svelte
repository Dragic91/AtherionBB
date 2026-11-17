<script lang="ts">
  import { t } from "$lib/i18n";
  // Client Screenshots/ folder: newest first, local tags + notes, rename, post to the community feed.
  import { art, artFallback } from "$lib/art";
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
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.screenshots")}</h1>
      <p>{t("shots.intro")}</p>
    </div>
    <div class="toolbar">
      <button class="btn" onclick={() => engine.openFolder("screenshots")}><Icon name="folder" size={15} />{t("shots.openFolder")}</button>
    </div>
  </header>

  <div class="toolbar" role="group" aria-label={t("pn.filter")}>
    <button class="chip" aria-pressed={tag === "all"} onclick={() => (tag = "all")}>{t("browse.ownAll")} · {shots?.length ?? 0}</button>
    {#each allTags as tg}<button class="chip" aria-pressed={tag === tg} onclick={() => (tag = tg)}><Icon name="tag" size={12} />{tg}</button>{/each}
  </div>

  <div class="split">
    <div class="grid">
      {#if !shots}
        {#each [0, 1, 2, 3, 4, 5] as _}<div class="skel tile-skel"></div>{/each}
      {/if}
      {#each shown as s (s.id)}
        <button class="tile" class:on={sel?.id === s.id} onclick={() => (sel = s)}>
          <span class="sr-only">{s.file}{s.note ? `: ${s.note}` : ""}, </span>
          <span class="img"><img src={art(s.image, true)} use:artFallback alt="" loading="lazy" /></span>
          {#if s.posted}<span class="posted"><Icon name="send" size={11} />{t("shots.posted")}</span>{/if}
          <span class="cap">{ago(s.takenAt, app.now)}</span>
        </button>
      {/each}
    </div>

    {#if sel}
      <aside class="detail panel">
        <div class="big"><img src={art(sel.image)} use:artFallback alt={sel.note || sel.file} /></div>
        <div class="db">
          <div class="field">
            <label for="fname">{t("shots.fileName")}</label>
            <input id="fname" class="input mono" value={sel.file} onchange={(e) => update({ file: (e.currentTarget as HTMLInputElement).value })} />
          </div>
          <div class="dim small">{bytes(sel.sizeBytes)} · {t("shots.taken", { ago: ago(sel.takenAt, app.now) })}</div>
          <div class="field">
            <span class="label">{t("shots.tags")}</span>
            <div class="tags">
              {#each sel.tags as tg}<span class="chip sm">{tg}<button class="x" aria-label={t("shots.removeTag", { tag: tg })} onclick={() => update({ tags: sel!.tags.filter((x) => x !== tg) })}><Icon name="close" size={11} /></button></span>{/each}
              <form onsubmit={(e) => { e.preventDefault(); if (newTag.trim()) { update({ tags: [...sel!.tags, newTag.trim().toLowerCase()] }); newTag = ""; } }}>
                <label class="sr-only" for="ntag">{t("shots.addTag")}</label>
                <input id="ntag" class="input tagin" placeholder={t("shots.tagPlaceholder")} bind:value={newTag} />
              </form>
            </div>
          </div>
          <div class="field">
            <label for="note">{t("shots.note")}</label>
            <textarea id="note" class="input ta" rows="2" value={sel.note} onchange={(e) => update({ note: (e.currentTarget as HTMLTextAreaElement).value })}></textarea>
          </div>
          <div class="field">
            <label for="desc">{t("shots.post")}</label>
            <input id="desc" class="input" placeholder={t("shots.postPlaceholder")} bind:value={desc} />
          </div>
          <button class="btn gold" disabled={sel.posted} onclick={async () => { shots = await engine.screenshotPost(sel!.id, desc); sel = shots.find((s) => s.id === sel?.id) ?? null; desc = ""; app.toast("success", t("shots.postedToast")); }}><Icon name="send" size={15} />{sel.posted ? t("shots.posted") : t("shots.postBtn")}</button>
        </div>
      </aside>
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
  .tile-skel { aspect-ratio: 16/10; }
  .tile { position: relative; padding: 0; border: 0; border-radius: var(--r-xs); overflow: hidden; background: var(--surface); aspect-ratio: 16/10; }
  .tile::after { content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 0 0 2px transparent; transition: box-shadow var(--t-fast); }
  .tile:hover::after { box-shadow: inset 0 0 0 2px rgba(255, 255, 255, 0.35); }
  .tile.on::after { box-shadow: inset 0 0 0 2px var(--accent); }
  .img { position: absolute; inset: 0; }
  .img img, .big img { width: 100%; height: 100%; object-fit: cover; }
  .posted { position: absolute; top: 6px; right: 6px; z-index: 2; display: inline-flex; gap: 4px; align-items: center; padding: 2px 7px; border-radius: var(--r-xs); background: color-mix(in srgb, var(--scrim) 80%, transparent); color: var(--text); font-size: 0.72rem; font-weight: 600; }
  .cap { position: absolute; left: 0; right: 0; bottom: 0; z-index: 2; padding: 14px 8px 5px; font-size: 0.78rem; color: #fff; background: linear-gradient(180deg, transparent, rgba(0, 0, 0, 0.65)); text-align: left; }
  .detail { overflow: hidden; position: sticky; top: 0; }
  .big { aspect-ratio: 16/10; overflow: hidden; }
  .db { padding: 14px 16px 16px; display: grid; gap: 12px; }
  .small { font-size: 0.82rem; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .chip.sm { height: 24px; padding: 0 4px 0 10px; font-size: 0.8rem; }
  .x { display: grid; place-items: center; width: 18px; height: 18px; border: 0; border-radius: 50%; background: none; color: var(--text-3); padding: 0; }
  .x:hover { background: rgba(255, 255, 255, 0.1); color: var(--text); }
  .tagin { height: 26px; width: 90px; font-size: 0.82rem; padding: 0 8px; }
  .ta { height: auto; padding: 8px 12px; resize: vertical; }
  @container page (max-width: 820px) { .split { grid-template-columns: minmax(0, 1fr) 270px; } .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); } }
</style>
