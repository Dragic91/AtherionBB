<script lang="ts">
  import * as engine from "$lib/engine";
  import type { DbResult, DbType } from "$lib/engine";
  import { onMount } from "svelte";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";

  let q = $state("");
  let type = $state<DbType | "all">("all");
  let results = $state<DbResult[] | null>(null);
  let t: ReturnType<typeof setTimeout> | undefined;
  async function search() {
    results = null;
    results = await engine.dbSearch(q, type);
  }
  onMount(search);
  const types: { v: DbType | "all"; l: string; i: IconName }[] = [
    { v: "all", l: "All", i: "book" },
    { v: "item", l: "Items", i: "shield" },
    { v: "quest", l: "Quests", i: "scroll" },
    { v: "npc", l: "NPCs", i: "user" },
    { v: "spell", l: "Spells", i: "spark" },
    { v: "zone", l: "Zones", i: "mountain" },
  ];
  const icon: Record<DbType, IconName> = { item: "shield", quest: "scroll", npc: "user", spell: "spark", zone: "mountain" };
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">The Explorers' Codex</div>
      <h1 class="h-display">World Database</h1>
      <p>Items, quests, NPCs, spells and zones — read live from the realm, so Reborn spells show their real values.</p>
    </div>
  </header>

  <div class="toolbar">
    <div class="search-box">
      <Icon name="search" />
      <label class="sr-only" for="dq">Search the database</label>
      <input id="dq" class="input" placeholder="Name or ID — e.g. Hammer, 18713, Fear Ward" bind:value={q} oninput={() => { clearTimeout(t); t = setTimeout(search, 250); }} />
    </div>
  </div>
  <div class="toolbar" role="group" aria-label="Type">
    {#each types as ty}
      <button class="chip" aria-pressed={type === ty.v} onclick={() => { type = ty.v; search(); }}><Icon name={ty.i} size={14} />{ty.l}</button>
    {/each}
  </div>

  <section class="panel res" aria-live="polite">
    {#if !q && type === "all"}<div class="hint-row"><Icon name="star" size={14} />No search yet — showing the legendary items of Bronzebeard.</div>{/if}
    {#if !results}
      {#each [0, 1, 2, 3, 4] as _}<div class="skel row-skel"></div>{/each}
    {:else if !results.length}
      <div class="empty"><Icon name="book" size={28} />Nothing found for “{q}”.</div>
    {:else}
      <table class="data">
        <thead><tr><th>Type</th><th>Name</th><th>Details</th><th>Level</th><th>ID</th></tr></thead>
        <tbody>
          {#each results as r (r.type + r.id)}
            <tr>
              <td><span class="ty"><Icon name={icon[r.type]} size={14} />{r.type}</span></td>
              <td><span class="nm {r.quality ? `q-${r.quality}` : ''}">{r.name}</span></td>
              <td class="dim">{r.subtitle}</td>
              <td class="num">{r.level ?? "—"}</td>
              <td class="num mono dim">{r.id}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </section>
</div>

<style>
  .res { padding: 8px 12px 12px; overflow-x: auto; }
  .hint-row { display: flex; align-items: center; gap: 8px; padding: 8px 4px 4px; font-size: 0.78rem; color: var(--gold-200); }
  .row-skel { height: 34px; margin: 8px 0; }
  .ty { display: inline-flex; align-items: center; gap: 6px; text-transform: capitalize; color: var(--text-2); }
  .ty :global(svg) { color: var(--gold-400); }
  .nm { font-weight: 650; }
  td.dim { color: var(--text-3); }
</style>
