<script lang="ts">
  import { clientIcon, itemIconUrl } from "$lib/model";
  import DressingRoom from "$lib/components/DressingRoom.svelte";
  // the 3D preview needs the shell (the mock build has no client)
  const inShell = import.meta.env.MODE !== "mock";
  let tryOn = $state(0);
  import { t, tk } from "$lib/i18n";
  import ItemTooltip from "$lib/components/ItemTooltip.svelte";
  import { itemTip } from "$lib/itemtip.svelte";
  import { icon as iconUrl, artFallback } from "$lib/art";
  import * as engine from "$lib/engine";
  import type { DbResult, DbType } from "$lib/engine";
  import { onMount } from "svelte";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";

  let q = $state("");
  let type = $state<DbType | "all">("all");
  let results = $state<DbResult[] | null>(null);
  let timer: ReturnType<typeof setTimeout> | undefined;
  async function search() {
    results = null;
    results = await engine.dbSearch(q, type);
  }
  onMount(() => {
    search();
    // item icons come from the shell's model service (the player's client): open it if nothing has yet
    if (inShell) void engine.modelStatus(true).catch(() => {});
  });
  const types = $derived<{ v: DbType | "all"; l: string; i: IconName }[]>([
    { v: "all", l: t("browse.ownAll"), i: "book" },
    { v: "item", l: t("db.items"), i: "shield" },
    { v: "quest", l: t("db.quests"), i: "scroll" },
    { v: "npc", l: t("db.npcs"), i: "user" },
    { v: "spell", l: t("db.spells"), i: "spark" },
    { v: "zone", l: t("db.zones"), i: "mountain" },
  ]);
  const typeLabel = (ty: string) => tk(`db.type.${ty}`, ty);
  const icon: Record<DbType, IconName> = { item: "shield", quest: "scroll", npc: "user", spell: "spark", zone: "mountain" };
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">{t("db.eyebrow")}</div>
      <h1 class="h-display">{t("db.title")}</h1>
      <p>{t("db.intro")}</p>
    </div>
  </header>

  <div class="toolbar">
    <div class="search-box">
      <Icon name="search" />
      <label class="sr-only" for="dq">{t("db.search")}</label>
      <input id="dq" class="input" placeholder={t("db.placeholder")} bind:value={q} oninput={() => { clearTimeout(timer); timer = setTimeout(search, 250); }} />
    </div>
  </div>
  <div class="toolbar" role="group" aria-label={t("db.typeCol")}>
    {#each types as ty}
      <button class="chip" aria-pressed={type === ty.v} onclick={() => { type = ty.v; search(); }}><Icon name={ty.i} size={14} />{ty.l}</button>
    {/each}
  </div>

  <section class="panel res" aria-live="polite">
    {#if !q && type === "all"}<div class="hint-row"><Icon name="star" size={14} />{t("db.noSearch")}</div>{/if}
    {#if !results}
      {#each [0, 1, 2, 3, 4] as _}<div class="skel row-skel"></div>{/each}
    {:else if !results.length}
      <div class="empty"><Icon name="book" size={28} />{t("db.nothing", { q })}</div>
    {:else}
      <table class="data">
        <thead><tr><th>{t("db.typeCol")}</th><th>{t("db.nameCol")}</th><th>{t("db.detailsCol")}</th><th>{t("db.levelCol")}</th><th>ID</th></tr></thead>
        <tbody>
          {#each results as r (r.type + r.id)}
            <tr>
              <td><span class="ty"><Icon name={icon[r.type]} size={14} />{typeLabel(r.type)}</span></td>
              <td><span class="nm-c"><span class="ico">{#if !r.icon && inShell && itemIconUrl(r.displayId)}<img src={itemIconUrl(r.displayId)} use:clientIcon={iconUrl(undefined)} alt="" loading="lazy" />{:else}<img src={iconUrl(r.icon)} use:artFallback alt="" loading="lazy" />{/if}</span><span class="nm {r.quality ? `q-${r.quality}` : ''}" use:itemTip={r.type === "item" ? r.id : 0}>{r.name}</span></span></td>
              <td class="dim">{r.subtitle}</td>
              <td class="num">{r.level ?? "—"}</td>
              <td class="num mono dim">{r.id}{#if inShell && r.type === "item"}<button class="icon-btn tryon" title={t("dressing.preview")} aria-label={t("dressing.preview")} onclick={() => (tryOn = r.id)}><Icon name="helm" size={15} /></button>{/if}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </section>
</div>

{#if tryOn}<DressingRoom itemId={tryOn} onclose={() => (tryOn = 0)} />{/if}
<ItemTooltip />

<style>
  .res { padding: 8px 12px 12px; overflow-x: auto; }
  .nm-c { display: inline-flex; align-items: center; gap: 10px; }
  .ico { flex: none; width: 24px; height: 24px; border-radius: 3px; overflow: hidden; background: var(--surface-2); box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.14); }
  .ico img { display: block; width: 100%; height: 100%; }
  .hint-row { display: flex; align-items: center; gap: 8px; padding: 8px 4px 4px; font-size: 0.78rem; color: var(--text-2); }
  .row-skel { height: 34px; margin: 8px 0; }
  .ty { display: inline-flex; align-items: center; gap: 6px; text-transform: capitalize; color: var(--text-2); }
  .ty :global(svg) { color: var(--text-3); }
  .nm { font-weight: 600; }
  td.dim { color: var(--text-3); }
  .tryon { margin-left: 6px; vertical-align: middle; }
</style>
