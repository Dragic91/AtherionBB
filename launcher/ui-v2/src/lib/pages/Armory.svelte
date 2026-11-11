<script lang="ts">
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { ArmoryResult } from "$lib/engine";
  import { ago, cap, int } from "$lib/format";
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";

  let q = $state("");
  let results = $state<ArmoryResult[] | null>(null);
  let sel = $state<ArmoryResult | null>(null);
  let t: ReturnType<typeof setTimeout> | undefined;
  async function search() {
    results = null;
    results = await engine.armorySearch(q);
    sel = results[0] ?? null;
  }
  onMount(search);
  function onInput() {
    clearTimeout(t);
    t = setTimeout(search, 250);
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Live from the realm</div>
      <h1 class="h-display">Armory</h1>
      <p>Search characters by name, guild, race, class or zone. Equipment links straight into the World Database.</p>
    </div>
  </header>

  <div class="search-box">
    <Icon name="search" />
    <label class="sr-only" for="aq">Search characters</label>
    <input id="aq" class="input" placeholder="Search characters — e.g. Thorgrim, Anvilmar Wardens, priest" bind:value={q} oninput={onInput} />
  </div>

  <div class="split">
    <div class="results panel" aria-live="polite">
      {#if !results}
        {#each [0, 1, 2, 3] as _}<div class="skel r-skel"></div>{/each}
      {:else if !results.length}
        <div class="empty"><Icon name="helm" size={28} />No character matches “{q}”.</div>
      {:else}
        {#each results as r}
          <button class="row cls-{r.cls}" class:on={sel?.name === r.name} onclick={() => (sel = r)}>
            <span class="crest">{r.name[0]}</span>
            <span class="rt"><b>{r.name}</b><span>{r.level} {r.race} {cap(r.cls)}{r.guild ? ` · <${r.guild}>` : ""}</span></span>
            <span class="il num">{r.itemLevel}<small>ilvl</small></span>
          </button>
        {/each}
      {/if}
    </div>

    {#if sel}
      {#key sel.name}
        <article class="sheet panel ornate cls-{sel.cls}" in:fade={{ duration: 220 }}>
          <div class="banner graded"><img src="/img/hall-sm.webp" alt="" /></div>
          <div class="head">
            <span class="crest big">{sel.name[0]}</span>
            <div>
              <h2>{sel.name}</h2>
              <div class="sub">Level {sel.level} {sel.race} <span class="cc">{cap(sel.cls)}</span>{#if sel.guild} · &lt;{sel.guild}&gt;{/if}</div>
            </div>
          </div>
          <dl class="facts">
            <div><dt>Item level</dt><dd class="num">{sel.itemLevel}</dd></div>
            <div><dt>Achievements</dt><dd class="num">{int(sel.achievementPoints)}</dd></div>
            <div><dt>Zone</dt><dd>{sel.zone}</dd></div>
            <div><dt>Last seen</dt><dd>{ago(sel.lastSeen, app.now)}</dd></div>
          </dl>
          <h3 class="h-section">Equipment</h3>
          <ul class="eq">
            {#each sel.equipment as e}
              <li>
                <span class="slot">{e.slot}</span>
                <button class="item q-{e.quality}" onclick={() => app.go("database")}>{e.item}</button>
                <span class="il num">{e.itemLevel}</span>
              </li>
            {/each}
          </ul>
        </article>
      {/key}
    {/if}
  </div>
</div>

<style>
  .split { display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 18px; align-items: start; }
  .results { padding: 8px; display: grid; gap: 4px; }
  .r-skel { height: 54px; }
  .row { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border: 1px solid transparent; border-radius: 10px; background: none; text-align: left; color: var(--text-2); }
  .row:hover { background: rgba(255, 220, 160, 0.05); }
  .row.on { border-color: var(--line-strong); background: linear-gradient(90deg, rgba(255, 180, 90, 0.13), transparent); }
  .crest { position: relative; display: grid; place-items: center; width: 38px; height: 38px; flex: none; color: var(--cls); font-family: var(--f-display); font-weight: 800; line-height: 1; z-index: 0; }
  .crest::before { content: ""; position: absolute; inset: 5px; transform: rotate(45deg); border-radius: 5px; border: 1.5px solid var(--cls); background: radial-gradient(circle, color-mix(in oklab, var(--cls) 28%, #120c08), #0c0907); z-index: -1; }
  .crest.big { width: 68px; height: 68px; font-size: 1.6rem; }
  .crest.big::before { inset: 9px; border-width: 2px; box-shadow: 0 0 22px -4px var(--cls); }
  .rt { flex: 1; display: grid; font-size: 0.74rem; color: var(--text-3); min-width: 0; }
  .rt b { font-size: 0.92rem; color: var(--cls); }
  .rt span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .il { font-family: var(--f-display); font-weight: 700; color: var(--gold-100); display: grid; justify-items: end; line-height: 1; }
  .il small { font-family: var(--f-ui); font-size: 0.58rem; color: var(--text-3); letter-spacing: 0.1em; text-transform: uppercase; }
  .sheet { overflow: hidden; padding-bottom: 18px; }
  .banner { height: 110px; }
  .banner::after { background: linear-gradient(180deg, transparent, rgba(9, 8, 7, 0.97)); }
  .head { display: flex; align-items: center; gap: 18px; padding: 0 24px; margin-top: -40px; position: relative; z-index: 2; }
  .head h2 { margin: 0; font-family: var(--f-display); font-size: 1.8rem; color: var(--cls); text-shadow: 0 2px 10px rgba(0, 0, 0, 0.8); }
  .sub { color: var(--text-2); font-size: 0.86rem; }
  .cc { color: var(--cls); font-weight: 650; }
  .facts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 18px 24px; }
  .facts div { padding: 10px 12px; border-radius: 8px; background: rgba(0, 0, 0, 0.3); border: 1px solid var(--line-cold); }
  dt { font-size: 0.62rem; font-weight: 750; letter-spacing: 0.14em; text-transform: uppercase; color: var(--text-3); }
  dd { margin: 2px 0 0; font-weight: 650; color: var(--text); }
  h3 { padding: 0 24px; margin-bottom: 8px; }
  .eq { list-style: none; margin: 0; padding: 0 24px; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 18px; }
  .eq li { min-width: 0; display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: 7px; background: rgba(0, 0, 0, 0.28); border: 1px solid var(--line-cold); }
  .slot { width: 70px; flex: none; font-size: 0.68rem; color: var(--text-3); text-transform: uppercase; letter-spacing: 0.1em; }
  .item { flex: 1; min-width: 0; border: 0; background: none; padding: 0; text-align: left; font-weight: 650; font-size: 0.86rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .item:hover { text-decoration: underline; text-underline-offset: 3px; }
  .eq .il { font-size: 0.8rem; }
  @container page (max-width: 820px) { .split { grid-template-columns: 250px minmax(0, 1fr); } .eq { grid-template-columns: minmax(0, 1fr); } .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
