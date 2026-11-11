<script lang="ts">
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull, Stats } from "$lib/engine";
  import { ago, cap, int } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";

  let stats = $state<Stats | null>(null);
  let chars = $state<CharacterFull[] | null>(null);
  onMount(async () => {
    [stats, chars] = await Promise.all([engine.statsGet(), engine.charactersGet()]);
  });
  type Key = "name" | "level" | "cls" | "playedSec" | "gold" | "honorKills" | "achievements" | "honor" | "lastSeen" | "guild";
  let sortKey = $state<Key>("level");
  let asc = $state(false);
  const sorted = $derived(
    [...(chars ?? [])].sort((a, b) => {
      const x = a[sortKey] ?? "";
      const y = b[sortKey] ?? "";
      const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return asc ? c : -c;
    }),
  );
  function sortBy(k: Key) {
    if (sortKey === k) asc = !asc;
    else {
      sortKey = k;
      asc = k === "name" || k === "cls" || k === "guild";
    }
  }
  const cols: { k: Key; l: string }[] = [
    { k: "name", l: "Character" }, { k: "level", l: "Level" }, { k: "cls", l: "Class" }, { k: "playedSec", l: "Played" },
    { k: "gold", l: "Gold" }, { k: "honorKills", l: "HK" }, { k: "achievements", l: "Achiev." }, { k: "honor", l: "Honor" },
    { k: "lastSeen", l: "Last seen" }, { k: "guild", l: "Guild" },
  ];
</script>

{#snippet bars(title: string, data: { label: string; value: number }[])}
  <section class="panel pad bars">
    <h2 class="h-section">{title}</h2>
    <ul>
      {#each data as d}
        {@const max = Math.max(...data.map((x) => x.value), 1)}
        <li>
          <span class="bl">{d.label}</span>
          <span class="track"><span class="bar" style:width={`${(d.value / max) * 100}%`}></span></span>
          <span class="bv num">{d.value}</span>
        </li>
      {/each}
    </ul>
  </section>
{/snippet}

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Your saga in numbers</div>
      <h1 class="h-display">Stats</h1>
      <p>Totals across every character on {app.session?.account.name ?? "your account"}.</p>
    </div>
  </header>

  <div class="tiles">
    {#if !stats}
      {#each Array(8) as _}<div class="skel tile-skel"></div>{/each}
    {:else}
      {#each stats.tiles as t}
        <div class="tile panel">
          <span class="tl">{t.label}</span>
          <span class="tv num">{t.value}</span>
          {#if t.hint}<span class="th">{t.hint}</span>{/if}
        </div>
      {/each}
    {/if}
  </div>

  {#if stats}
    <div class="three">
      {@render bars("By class", stats.byClass)}
      {@render bars("By race", stats.byRace)}
      {@render bars("By level", stats.byLevelBand)}
    </div>
  {/if}

  <section class="panel tablewrap" aria-label="Characters">
    <table class="data">
      <thead>
        <tr>
          {#each cols as c}
            <th aria-sort={sortKey === c.k ? (asc ? "ascending" : "descending") : undefined}>
              <button onclick={() => sortBy(c.k)}>{c.l}{#if sortKey === c.k}<Icon name={asc ? "chevUp" : "chevDown"} size={12} />{/if}</button>
            </th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each sorted as c (c.guid)}
          <tr class="cls-{c.cls}">
            <td><b class="cn">{c.name}</b>{#if c.online}<span class="on">online</span>{/if}</td>
            <td class="num">{c.level}</td>
            <td>{cap(c.cls)}</td>
            <td class="num">{Math.round(c.playedSec / 3600)} h</td>
            <td class="num gold">{int(c.gold)} g</td>
            <td class="num">{int(c.honorKills)}</td>
            <td class="num">{c.achievements}</td>
            <td class="num">{int(c.honor)}</td>
            <td>{ago(c.lastSeen, app.now)}</td>
            <td class="dim">{c.guild ?? "—"}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </section>
</div>

<style>
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .tile-skel { height: 84px; border-radius: var(--radius-l); }
  .tile { padding: 12px 14px; display: grid; gap: 2px; }
  .tl { font-size: 0.62rem; font-weight: 750; letter-spacing: 0.16em; text-transform: uppercase; color: var(--text-3); }
  .tv { font-family: var(--f-ui); font-weight: 750; letter-spacing: -0.01em; font-size: 1.55rem; color: var(--gold-50); line-height: 1.2; }
  .th { font-size: 0.72rem; color: var(--text-2); }
  .three { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .bars ul { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 7px; }
  .bars li { display: grid; grid-template-columns: 70px 1fr 24px; gap: 10px; align-items: center; font-size: 0.78rem; }
  .bl { color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .track { height: 8px; border-radius: 4px; background: rgba(0, 0, 0, 0.5); box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.6); overflow: hidden; }
  .bar { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #8a5418, #e4b263); box-shadow: 0 0 8px rgba(255, 170, 80, 0.5); }
  .bv { text-align: right; color: var(--text); }
  .tablewrap { padding: 6px 10px; overflow-x: auto; }
  .cn { color: var(--cls); }
  .on { margin-left: 8px; font-size: 0.6rem; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase; color: var(--ok); }
  .gold { color: var(--gold-200); }
  .dim { color: var(--text-3); }
  @container page (max-width: 820px) { .three { grid-template-columns: 1fr 1fr; } }
</style>
