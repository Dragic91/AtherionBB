<script lang="ts">
  import { className, raceName, statTile } from "$lib/i18n/engine-text";
  import { dt, t, tn } from "$lib/i18n";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull, PlaySessions, Stats } from "$lib/engine";
  import { ago, date, duration, int } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";

  let stats = $state<Stats | null>(null);
  let chars = $state<CharacterFull[] | null>(null);
  let play = $state<PlaySessions | null>(null);
  onMount(async () => {
    [stats, chars, play] = await Promise.all([engine.statsGet(), engine.charactersGet(), engine.playSessionsGet()]);
  });
  const hhmm = (ts: number) => dt(ts, { hour: "2-digit", minute: "2-digit" });
  // session length in whole minutes (seconds are noise here)
  const length = (sec: number) => (sec < 60 ? t("stats.underMin") : sec < 3600 ? t("fmt.min", { m: String(Math.round(sec / 60)) }) : duration(Math.round(sec / 60) * 60));
  const profileName = (p: string) => (p === "hd" ? t("profile.hd") : p === "pristine" ? t("profile.std") : p);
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
  const cols = $derived<{ k: Key; l: string }[]>([
    { k: "name", l: t("stats.col.character") }, { k: "level", l: t("db.levelCol") }, { k: "cls", l: t("stats.col.class") }, { k: "playedSec", l: t("stats.tile.played") },
    { k: "gold", l: t("stats.tile.gold") }, { k: "honorKills", l: t("stats.col.hk") }, { k: "achievements", l: t("stats.col.achiev") }, { k: "honor", l: t("stats.col.honor") },
    { k: "lastSeen", l: t("armory.lastSeen") }, { k: "guild", l: t("stats.col.guild") },
  ]);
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
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.stats")}</h1>
      <p>{t("stats.intro", { name: app.session?.account.name ?? t("co.yourAccount") })}</p>
    </div>
  </header>

  <div class="tiles">
    {#if !stats}
      {#each Array(8) as _}<div class="skel tile-skel"></div>{/each}
    {:else}
      {#each stats.tiles.map(statTile) as tile}
        <div class="tile panel">
          <span class="tl">{tile.label}</span>
          <span class="tv num">{tile.value}</span>
          {#if tile.hint}<span class="th">{tile.hint}</span>{/if}
        </div>
      {/each}
    {/if}
  </div>

  {#if stats}
    <div class="three">
      {@render bars(t("stats.byClass"), stats.byClass.map((x) => ({ ...x, label: className(x.label) })))}
      {@render bars(t("stats.byRace"), stats.byRace.map((x) => ({ ...x, label: raceName(x.label) })))}
      {@render bars(t("stats.byLevel"), stats.byLevelBand)}
    </div>
  {/if}

  <section class="panel pad playtime" aria-labelledby="pt-h">
    <div class="pt-head">
      <div>
        <h2 class="h-section" id="pt-h">{t("stats.playTime")}</h2>
        <p class="dim small">{t("stats.playTimeHint")}</p>
      </div>
      {#if play}
        <div class="pt-total">
          <span class="tl">{t("co.total")}</span>
          <span class="tv num" data-testid="playtime-total">{duration(play.totalSec)}</span>
          <span class="th">{tn("stats.sessions", play.count)}{#if play.unknown}{` · ${t("stats.unknownLength", { n: play.unknown })}`}{/if}</span>
        </div>
      {/if}
    </div>
    {#if !play}
      <div class="skel pt-skel"></div>
    {:else if !play.recent.length}
      <p class="empty-line dim">{t("stats.noSessions")}</p>
    {:else}
      <table class="data" aria-label={t("stats.recent")}>
        <thead><tr><th>{t("stats.started")}</th><th>{t("stats.col.character")}</th><th>{t("stats.realm")}</th><th>{t("stats.profile")}</th><th class="r">{t("stats.length")}</th></tr></thead>
        <tbody>
          {#each play.recent as p (p.start)}
            <tr>
              <td><span class="num">{date(p.start)}</span> <span class="dim num">{hhmm(p.start)}</span></td>
              <td>{#if p.character}<b>{p.character}</b>{:else}<span class="dim">{t("stats.unknown")}</span>{/if}</td>
              <td>{p.realm ?? "—"}</td>
              <td class="dim">{profileName(p.profile)}</td>
              <td class="r num">
                {#if p.running}<span class="live">{t("stats.inProgress")}</span>
                {:else if p.end === null}<span class="dim" title={t("stats.lengthUnknownTip")}>{t("stats.lengthUnknown")}</span>
                {:else}{length((p.end - p.start) / 1000)}{#if p.crashed}<span class="crashed">{t("stats.crashed")}</span>{/if}{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </section>

  <section class="panel tablewrap" aria-label={t("game.characters")}>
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
            <td><b class="cn">{c.name}</b>{#if c.online}<span class="on">{t("realm.online")}</span>{/if}</td>
            <td class="num">{c.level}</td>
            <td>{className(c.cls)}</td>
            <td class="num">{t("stats.hours", { n: Math.round(c.playedSec / 3600) })}</td>
            <td class="num gold">{t("stats.goldValue", { n: int(c.gold) })}</td>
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
  .tile-skel { height: 84px; }
  .tile { padding: 14px 16px; display: grid; gap: 2px; }
  .tl { font-family: var(--f-head); font-size: 0.74rem; font-weight: 700; text-transform: uppercase; color: var(--text-3); }
  .tv { font-family: var(--f-head); font-weight: 700; font-size: 1.55rem; color: var(--text); line-height: 1.2; }
  .th { font-size: 0.8rem; color: var(--text-2); }
  .three { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .bars :global(.h-section) { font-size: 0.95rem; }
  .bars ul { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 8px; }
  .bars li { display: grid; grid-template-columns: 72px 1fr 26px; gap: 10px; align-items: center; font-size: 0.86rem; }
  .bl { color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .track { height: 6px; border-radius: 3px; background: var(--control); overflow: hidden; }
  .bar { display: block; height: 100%; border-radius: inherit; background: var(--accent); }
  .bv { text-align: right; color: var(--text); }
  .tablewrap { padding: 6px 12px; overflow-x: auto; }
  .cn { color: var(--cls); }
  .on { margin-left: 8px; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; color: var(--ok); }
  .gold { color: #ffd100; } /* WoW money gold (game colour, not the palette) */
  .dim { color: var(--text-3); }
  .small { font-size: 0.84rem; }
  .playtime { display: grid; gap: 12px; }
  .pt-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }
  .pt-head p { margin: 4px 0 0; }
  .pt-total { display: grid; justify-items: end; gap: 2px; text-align: right; }
  .pt-skel { height: 120px; }
  .empty-line { margin: 0; font-size: 0.9rem; }
  .r { text-align: right; }
  .live { font-size: 0.78rem; font-weight: 700; text-transform: uppercase; color: var(--ok); }
  .crashed { margin-left: 8px; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; color: var(--warn); }
  @container page (max-width: 820px) { .three { grid-template-columns: 1fr 1fr; } }
</style>
