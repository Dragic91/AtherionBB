<script lang="ts">
  import { className, raceName, slotLabel } from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  import ItemTooltip from "$lib/components/ItemTooltip.svelte";
  import { itemTip } from "$lib/itemtip.svelte";
  import Avatar from "$lib/components/Avatar.svelte";
  import { crest, crestIcon, specArt, icon as iconUrl, artFallback } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { ArmoryResult } from "$lib/engine";
  import { ago, int } from "$lib/format";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import CharacterViewer from "$lib/components/CharacterViewer.svelte";
  import { clientIcon, itemIconUrl, lookQuery } from "$lib/model";
  // the mock build has no client: item icons from the player's client only in the real app
  const inShell = import.meta.env.MODE !== "mock";

  let q = $state("");
  let results = $state<ArmoryResult[] | null>(null);
  let sel = $state<ArmoryResult | null>(null);
  /** compare: the pinned character; picking another one in the list shows both side by side */
  let pinned = $state<ArmoryResult | null>(null);
  const comparing = $derived(!!pinned && !!sel && pinned.name !== sel.name);
  type Eq = ArmoryResult["equipment"][number];
  const rows = $derived.by(() => {
    if (!pinned || !sel) return [] as { slot: Eq["slot"]; a?: Eq; b?: Eq }[];
    const order: Eq["slot"][] = [];
    for (const e of [...pinned.equipment, ...sel.equipment]) if (!order.includes(e.slot)) order.push(e.slot);
    return order.map((slot) => ({ slot, a: pinned!.equipment.find((e) => e.slot === slot), b: sel!.equipment.find((e) => e.slot === slot) }));
  });
  const signed = (n: number) => (n > 0 ? `+${n}` : String(n));
  let timer: ReturnType<typeof setTimeout> | undefined;
  /** `want` = a character name to select (deep link); otherwise the first hit. */
  async function search(want?: string) {
    results = null;
    const r = await engine.armorySearch(q);
    results = r;
    sel = (want && r.find((x) => x.name.toLowerCase() === want.toLowerCase())) || r[0] || null;
  }
  // `atherion://armory/<name>` (app.armoryQuery): search that name, select it; the sheet shows the 3D view
  $effect(() => {
    const want = app.armoryQuery;
    if (!want) return;
    app.armoryQuery = null;
    clearTimeout(timer);
    q = want;
    void search(want);
  });
  onMount(() => {
    if (!q) void search();
  });
  function onInput() {
    clearTimeout(timer);
    timer = setTimeout(() => void search(), 250);
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">{t("db.eyebrow")}</div>
      <h1 class="h-display">{t("page.armory")}</h1>
      <p>{t("armory.intro")}</p>
    </div>
  </header>

  <div class="search-box">
    <Icon name="search" />
    <label class="sr-only" for="aq">{t("armory.search")}</label>
    <input id="aq" class="input" placeholder={t("armory.placeholder")} bind:value={q} oninput={onInput} />
  </div>

  <div class="split">
    <div class="results panel" aria-live="polite">
      {#if !results}
        {#each [0, 1, 2, 3] as _}<div class="skel r-skel"></div>{/each}
      {:else if !results.length}
        <div class="empty"><Icon name="helm" size={28} />{t("armory.nothing", { q })}</div>
      {:else}
        {#each results as r}
          <button class="row cls-{r.cls}" class:on={sel?.name === r.name} onclick={() => (sel = r)}>
            <span class="crest"><Avatar cls={r.cls} size={22} /><img src={crestIcon(r.cls)} use:artFallback alt="" /></span>
            <span class="rt"><b>{r.name}</b><span>{r.level} {raceName(r.race)} {className(r.cls)}{r.guild ? ` · <${r.guild}>` : ""}</span></span>
            <span class="il num">{r.itemLevel}<small>{t("armory.ilvl")}</small></span>
          </button>
        {/each}
      {/if}
    </div>

    {#if comparing && pinned && sel}
      <article class="compare panel" in:fade={{ duration: 220 }} aria-label={t("armory.compareTitle", { a: pinned.name, b: sel.name })}>
        <div class="c-head">
          <h2 class="h-title">{t("armory.compareTitle", { a: pinned.name, b: sel.name })}</h2>
          <button class="btn sm" onclick={() => (pinned = null)}><Icon name="close" size={15} />{t("armory.stopCompare")}</button>
        </div>
        <div class="c-cols">
          {#each [pinned, sel] as c (c.name)}
            <div class="c-col cls-{c.cls}">
              <div class="c-name"><b>{c.name}</b><span>{c.level} {raceName(c.race)} {className(c.cls)}</span></div>
              <div class="c-view"><CharacterViewer query={lookQuery(c)} name={c.name} /></div>
              <div class="c-il"><span>{t("armory.itemLevel")}</span><b class="num">{c.itemLevel}</b></div>
            </div>
          {/each}
        </div>
        <table class="data c-table">
          <thead><tr><th scope="col">{t("armory.slot")}</th><th scope="col">{pinned.name}</th><th scope="col">{sel.name}</th><th scope="col" class="r">{t("armory.diff")}</th></tr></thead>
          <tbody>
            {#each rows as r}
              {@const d = (r.b?.itemLevel ?? 0) - (r.a?.itemLevel ?? 0)}
              <tr>
                <th scope="row" class="slot">{slotLabel(r.slot)}</th>
                <td>{#if r.a}<button class="item q-{r.a.quality}" use:itemTip={r.a.itemId}>{r.a.item}</button> <span class="num dim">{r.a.itemLevel}</span>{:else}<span class="dim">—</span>{/if}</td>
                <td>{#if r.b}<button class="item q-{r.b.quality}" use:itemTip={r.b.itemId}>{r.b.item}</button> <span class="num dim">{r.b.itemLevel}</span>{:else}<span class="dim">—</span>{/if}</td>
                <td class="r num" class:up={d > 0} class:down={d < 0}>{d ? signed(d) : "="}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </article>
    {:else if sel}
      {#key sel.name}
        <article class="sheet panel cls-{sel.cls}" in:fade={{ duration: 220 }}>
          <div class="banner" aria-hidden="true"><img src={specArt(sel.cls)} use:artFallback alt="" /></div>
          <div class="head">
            <span class="emblem" aria-hidden="true"><img src={crest(sel.cls)} use:artFallback alt="" /></span>
            <div>
              <h2>{sel.name}</h2>
              <div class="sub">{t("armory.level", { n: sel.level })} {raceName(sel.race)} <span class="cc">{className(sel.cls)}</span>{#if sel.guild}{" · "}&lt;{sel.guild}&gt;{/if}</div>
            </div>
            <button class="btn sm cmp" aria-pressed={pinned?.name === sel.name} onclick={() => (pinned = pinned?.name === sel!.name ? null : sel)}><Icon name="swap" size={15} />{t("armory.compare")}</button>
          </div>
          {#if pinned?.name === sel.name}<p class="hint" role="status">{t("armory.compareHint", { name: sel.name })}</p>{/if}
          <dl class="facts">
            <div><dt>{t("armory.itemLevel")}</dt><dd class="num">{sel.itemLevel}</dd></div>
            <div><dt>{t("stats.tile.achievements")}</dt><dd class="num">{int(sel.achievementPoints)}</dd></div>
            <div><dt>{t("db.type.zone")}</dt><dd>{sel.zone}</dd></div>
            <div><dt>{t("armory.lastSeen")}</dt><dd>{ago(sel.lastSeen, app.now)}</dd></div>
          </dl>
          <div class="body">
            <div class="view3d"><CharacterViewer query={lookQuery(sel)} name={sel.name} /></div>
            <div class="gear">
          <h3 class="caps eqh">{t("armory.equipment")}</h3>
          <ul class="eq">
            {#each sel.equipment as e}
              <li>
                <span class="slot">{slotLabel(e.slot)}</span>
                <button class="item q-{e.quality}" use:itemTip={e.itemId} onclick={() => app.go("database")}><span class="ico">{#if !e.icon && inShell && itemIconUrl(e.displayId)}<img src={itemIconUrl(e.displayId)} use:clientIcon={iconUrl(undefined)} alt="" loading="lazy" />{:else}<img src={iconUrl(e.icon)} use:artFallback alt="" loading="lazy" />{/if}</span>{e.item}</button>
                <span class="il num">{e.itemLevel}</span>
              </li>
            {/each}
          </ul>
            </div>
          </div>
        </article>
      {/key}
    {/if}
  </div>
</div>

<ItemTooltip />

<style>
  .split { display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 16px; align-items: start; }
  .results { padding: 6px 0; display: grid; }
  .r-skel { height: 54px; margin: 4px 8px; }
  .row { display: flex; align-items: center; gap: 12px; padding: 9px 14px; border: 0; background: none; text-align: left; color: var(--text-2); }
  .row:hover { background: rgba(255, 255, 255, 0.04); }
  .row.on { background: var(--control); box-shadow: inset 3px 0 0 var(--accent); }
  .row.on .rt, .row.on .il small { color: var(--text-2); }
  .crest { display: grid; place-items: center; width: 36px; height: 36px; flex: none; border-radius: var(--r-xs); background: var(--avatar-bg); color: var(--cls); font-family: var(--f-head); font-weight: 700; box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.12); }
  .banner { position: relative; height: 150px; margin: -24px 0 -64px; overflow: hidden; background: var(--bg-raised); }
  .banner img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 20%; }
  .banner::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, color-mix(in srgb, var(--surface) 10%, transparent) 0%, var(--surface) 100%); }
  .head { position: relative; }
  .emblem { position: relative; display: block; width: 76px; height: 88px; flex: none; }
  .emblem img { width: 100%; height: 100%; object-fit: contain; filter: drop-shadow(0 3px 8px rgba(0, 0, 0, 0.6)); }
  .rt { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr); font-size: 0.84rem; color: var(--text-3); min-width: 0; }
  .rt b { font-size: 0.98rem; color: var(--cls); font-weight: 600; }
  .rt span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .il { font-family: var(--f-head); font-weight: 700; color: var(--text); display: grid; justify-items: end; line-height: 1.1; }
  .il small { font-size: 0.66rem; color: var(--text-3); text-transform: uppercase; }
  .sheet { overflow: hidden; padding: 24px 0 20px; }
  .head { display: flex; align-items: center; gap: 18px; padding: 0 24px; }
  .head h2 { margin: 0; font-size: 1.7rem; font-weight: 700; color: var(--cls); }
  .sub { color: var(--text-2); font-size: 0.94rem; }
  .cc { color: var(--cls); font-weight: 600; }
  .facts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 18px 24px; }
  .facts div { min-width: 0; padding: 10px 12px; border-radius: var(--r-s); background: var(--bg-raised); overflow-wrap: anywhere; hyphens: auto; }
  dt { font-family: var(--f-head); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  dd { margin: 2px 0 0; font-weight: 600; color: var(--text); }
  /* 3D view left of the gear list (the 2D sheet stays the fallback: crest, facts, equipment) */
  .body { display: grid; grid-template-columns: minmax(200px, 260px) minmax(0, 1fr); gap: 16px; padding: 0 24px; align-items: stretch; }
  .view3d { min-width: 0; height: 400px; }
  .gear { min-width: 0; }
  /* beside the 3D view: the slot name sits above the item so item names keep the full row */
  .gear .eq li { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "slot il" "item il"; gap: 0 10px; padding: 5px 10px; }
  .gear .slot { grid-area: slot; width: auto; font-size: 0.7rem; line-height: 1.2; }
  .gear .item { grid-area: item; }
  .gear .eq .il { grid-area: il; align-self: center; }
  .eqh { margin: 0 0 8px; }
  .eq { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px 14px; }
  .eq li { min-width: 0; display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: var(--r-xs); background: var(--bg-raised); }
  .slot { width: 72px; flex: none; font-size: 0.78rem; color: var(--text-3); }
  .item { flex: 1; min-width: 0; border: 0; background: none; padding: 0; text-align: left; font-weight: 600; font-size: 0.92rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .crest { position: relative; overflow: hidden; }
  .crest img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .ico { display: inline-block; width: 22px; height: 22px; margin: -3px 8px 0 0; border-radius: 3px; overflow: hidden; background: var(--surface-2); box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.14); vertical-align: middle; }
  .ico img { display: block; width: 100%; height: 100%; }
  .item:hover { text-decoration: underline; text-underline-offset: 3px; }
  .eq .il { font-size: 0.86rem; }
  .cmp { margin-left: auto; align-self: flex-start; }
  .cmp[aria-pressed="true"] { border-color: var(--accent); color: var(--accent); }
  .hint { margin: 10px 24px 0; padding: 8px 12px; border-radius: var(--r-s); background: var(--accent-tint); color: var(--text); font-size: 0.88rem; }
  .compare { padding: 18px 20px 20px; display: grid; gap: 14px; }
  .c-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .c-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .c-col { display: grid; gap: 8px; min-width: 0; }
  .c-name { display: grid; }
  .c-name b { color: var(--cls); font-family: var(--f-head); font-size: 1.15rem; }
  .c-name span { color: var(--text-3); font-size: 0.86rem; }
  .c-view { height: 360px; min-width: 0; }
  .c-il { display: flex; justify-content: space-between; align-items: baseline; padding: 8px 12px; border-radius: var(--r-s); background: var(--bg-raised); }
  .c-il span { font-family: var(--f-head); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-3); }
  .c-il b { font-family: var(--f-head); font-size: 1.2rem; }
  .c-table td, .c-table th { white-space: normal; }
  .c-table .slot { color: var(--text-3); font-weight: 400; text-transform: none; letter-spacing: 0; font-family: var(--f-ui); font-size: 0.82rem; }
  .c-table .item { font-size: 0.88rem; white-space: normal; }
  .c-table .r { text-align: right; }
  .up { color: var(--ok); }
  .down { color: var(--err-text); }
  /* narrow windows: the 3D view stacks above the equipment list */
  @container page (max-width: 820px) { .split { grid-template-columns: 250px minmax(0, 1fr); } .body { grid-template-columns: minmax(0, 1fr); } .view3d { height: 340px; } .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
