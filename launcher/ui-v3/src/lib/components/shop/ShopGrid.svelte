<script lang="ts">
  // Card grid with one tab stop and arrow-key / controller movement (roving tabindex, spec §13.2.4 / §13.5 #16):
  // ←/→ previous/next card, ↑/↓ the card above/below, Home/End first/last, Enter opens, the heart is reached with Tab.
  import * as engine from "$lib/engine";
  import type { ShopCategory, ShopOffer } from "$lib/engine";
  import OfferCard from "./OfferCard.svelte";

  let { offers, categories, label, onopen }: { offers: ShopOffer[]; categories: ShopCategory[]; label: string; onopen: (sku: string) => void } = $props();
  let active = $state(0);
  let grid: HTMLElement | undefined = $state();
  const catOf = (o: ShopOffer) => engine.categoryOf(categories, o);
  $effect(() => {
    if (active >= offers.length) active = Math.max(0, offers.length - 1);
  });

  function cards(): HTMLElement[] {
    return grid ? [...grid.querySelectorAll<HTMLElement>("[data-card]")] : [];
  }
  function cols(list: HTMLElement[]): number {
    if (!list.length) return 1;
    const top = list[0].getBoundingClientRect().top;
    return Math.max(1, list.filter((c) => Math.abs(c.getBoundingClientRect().top - top) < 4).length);
  }
  function key(e: KeyboardEvent) {
    const list = cards();
    const i = list.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    const c = cols(list);
    let n = i;
    if (e.key === "ArrowRight") n = Math.min(list.length - 1, i + 1);
    else if (e.key === "ArrowLeft") n = Math.max(0, i - 1);
    else if (e.key === "ArrowDown") n = Math.min(list.length - 1, i + c);
    else if (e.key === "ArrowUp") n = i - c >= 0 ? i - c : i;
    else if (e.key === "Home") n = 0;
    else if (e.key === "End") n = list.length - 1;
    else return;
    e.preventDefault();
    active = n;
    list[n].focus();
    list[n].scrollIntoView({ block: "nearest" });
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<ul class="grid" bind:this={grid} aria-label={label} onkeydown={key}>
  {#each offers as o, i (o.sku)}
    <li><OfferCard offer={o} category={catOf(o)} tabindex={i === active ? 0 : -1} onopen={() => { active = i; onopen(o.sku); }} /></li>
  {/each}
</ul>

<style>
  .grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(208px, 1fr)); gap: 16px; }
  .grid li { min-width: 0; display: grid; }
</style>
