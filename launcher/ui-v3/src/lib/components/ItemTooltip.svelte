<script lang="ts">
  // The page's single item tooltip (see $lib/itemtip.svelte.ts): WoW-style lines from the world database.
  import * as engine from "$lib/engine";
  import { QUALITY, armorType, bonding, equipLine, isPrimary, money, primaryLine, slotName, spellTrigger, tip, weaponType } from "$lib/itemtip.svelte";
  import { num, t } from "$lib/i18n";

  type Item = Awaited<ReturnType<typeof engine.dbItem>>;
  let item = $state<Item>(null);
  let loadedFor = 0;
  let box = $state<HTMLDivElement>();
  let pos = $state({ left: 0, top: 0 });

  $effect(() => {
    const id = tip.id;
    if (!tip.open || !id || id === loadedFor) return;
    loadedFor = id;
    item = null;
    engine.dbItem(id).then((d) => {
      if (tip.id === id) item = d;
    });
  });

  // keep the tooltip on screen: right of the anchor, else left of it; never below the window
  $effect(() => {
    void item;
    if (!tip.open || !box) return;
    const w = box.offsetWidth;
    const h = box.offsetHeight;
    let left = tip.x + 12;
    if (left + w > window.innerWidth - 8) left = Math.max(8, tip.x - tip.w - w - 12);
    const top = Math.min(Math.max(8, tip.y), window.innerHeight - h - 8);
    pos = { left, top };
  });

  const type = $derived.by(() => {
    if (!item) return "";
    if (item.class === 4) return armorType(item.subclass);
    if (item.class === 2) return weaponType(item.subclass);
    return "";
  });
  const dps = $derived(item && item.damage.delayMs > 0 && item.damage.max > 0 ? ((item.damage.min + item.damage.max) / 2 / (item.damage.delayMs / 1000)) : 0);
</script>

{#if tip.open && tip.id}
  <div class="tt" bind:this={box} style:left="{pos.left}px" style:top="{pos.top}px" role="tooltip">
    {#if !item}
      <div class="dim">{t("common.loadingDots")}</div>
    {:else}
      <div class="name q-{QUALITY[item.quality] ?? 'common'}">{item.name}</div>
      {#if item.itemLevel}<div class="ilvl">{t("item.level", { n: item.itemLevel })}</div>{/if}
      {#if bonding(item.bonding)}<div>{bonding(item.bonding)}</div>{/if}
      {#if slotName(item.inventoryType) || type}
        <div class="row"><span>{slotName(item.inventoryType)}</span><span>{type}</span></div>
      {/if}
      {#if item.damage.max > 0}
        <div class="row"><span>{t("item.damage", { min: Math.round(item.damage.min), max: Math.round(item.damage.max) })}</span><span>{t("item.speed", { n: num(item.damage.delayMs / 1000, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) })}</span></div>
        {#if dps}<div>{t("item.dps", { n: num(dps, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })}</div>{/if}
      {/if}
      {#if item.armor}<div>{t("item.armorValue", { n: item.armor })}</div>{/if}
      {#each item.stats.filter((s) => isPrimary(s.type)) as s}<div>{primaryLine(s.type, s.value)}</div>{/each}
      {#if item.maxDurability}<div>{t("item.durability", { n: item.maxDurability })}</div>{/if}
      {#if item.requiredLevel > 1}<div>{t("item.reqLevel", { n: item.requiredLevel })}</div>{/if}
      {#each item.stats.filter((s) => !isPrimary(s.type)) as s}<div class="green">{equipLine(s.type, s.value)}</div>{/each}
      {#each item.spells as sp}<div class="green">{spellTrigger(sp.trigger)} {sp.name}</div>{/each}
      {#if item.description}<div class="desc">"{item.description}"</div>{/if}
      {#if item.sellPrice}
        {@const m = money(item.sellPrice)}
        <div class="sell">{t("item.sellPrice")} {#if m.g}<span class="g">{m.g}</span>{/if}{#if m.s || m.g}<span class="s">{m.s}</span>{/if}<span class="c">{m.c}</span></div>
      {/if}
    {/if}
  </div>
{/if}

<style>
  .tt {
    position: fixed;
    z-index: 60;
    width: 300px;
    padding: 10px 12px;
    border-radius: 6px;
    background: rgba(8, 12, 24, 0.96);
    border: 1px solid rgba(220, 220, 255, 0.28);
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55);
    color: #fff;
    font-size: 0.8rem;
    line-height: 1.38;
    pointer-events: none;
  }
  .name { font-size: 0.95rem; font-weight: 600; margin-bottom: 1px; }
  .ilvl { color: #ffd100; }
  .row { display: flex; justify-content: space-between; gap: 12px; }
  .green { color: #1eff00; }
  .desc { color: #ffd100; }
  .dim { color: var(--text-3); }
  .sell { margin-top: 2px; }
  .sell span { margin-left: 4px; }
  .sell .g::after { content: "g"; color: #ffd700; margin-left: 1px; }
  .sell .s::after { content: "s"; color: #c7c7cf; margin-left: 1px; }
  .sell .c::after { content: "c"; color: #c7883f; margin-left: 1px; }
  .q-poor { color: #9d9d9d; }
  .q-common { color: #fff; }
  .q-uncommon { color: #1eff00; }
  .q-rare { color: #0070dd; }
  .q-epic { color: #a335ee; }
  .q-legendary { color: #ff8000; }
  .q-artifact { color: #e6cc80; }
  .q-heirloom { color: #e6cc80; }
</style>
