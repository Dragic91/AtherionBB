<script lang="ts">
  import { t } from "$lib/i18n";
  // Shop search with suggestions (spec §13.5 #11, /v1/shop/search/suggest): an ARIA 1.2 combobox. Type 2+ characters
  // for up to 8 suggestions (items and categories); ↑/↓ choose, Enter opens the suggestion or searches the text,
  // Esc closes the list (a second Esc clears the text).
  import * as engine from "$lib/engine";
  import type { ShopSuggestion } from "$lib/engine";
  import { shop } from "$lib/shop.svelte";
  import Icon from "../Icon.svelte";

  let text = $state(shop.query.q ?? "");
  let list = $state<ShopSuggestion[]>([]);
  let open = $state(false);
  let sel = $state(-1);
  let timer: ReturnType<typeof setTimeout> | undefined;
  const lid = "shop-suggest";

  function input() {
    clearTimeout(timer);
    sel = -1;
    if (text.trim().length < 2) {
      list = [];
      open = false;
      return;
    }
    timer = setTimeout(async () => {
      list = await engine.shopSuggest(text);
      open = list.length > 0;
    }, 160);
  }
  function choose(s: ShopSuggestion | null) {
    open = false;
    if (s?.kind === "offer" && s.sku) return shop.openOffer(s.sku);
    if (s?.kind === "category" && s.slug) {
      text = "";
      return shop.open("browse", { cat: s.slug });
    }
    shop.open("browse", { ...shop.query, q: text.trim() || undefined, cat: undefined, page: undefined });
  }
  function key(e: KeyboardEvent) {
    if (e.key === "ArrowDown" && list.length) {
      e.preventDefault();
      open = true;
      sel = (sel + 1) % list.length;
    } else if (e.key === "ArrowUp" && list.length) {
      e.preventDefault();
      open = true;
      sel = sel <= 0 ? list.length - 1 : sel - 1;
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(open && sel >= 0 ? list[sel] : null);
    } else if (e.key === "Escape") {
      e.stopPropagation();
      if (open) open = false;
      else text = "";
    }
  }
</script>

<div class="sb">
  <Icon name="search" size={16} />
  <label class="sr-only" for="shop-q">{t("search.label")}</label>
  <input
    id="shop-q"
    class="input"
    type="search"
    placeholder={t("search.placeholder")}
    autocomplete="off"
    role="combobox"
    aria-autocomplete="list"
    aria-expanded={open}
    aria-controls={lid}
    aria-activedescendant={open && sel >= 0 ? `${lid}-${sel}` : undefined}
    bind:value={text}
    oninput={input}
    onkeydown={key}
    onblur={() => setTimeout(() => (open = false), 120)}
  />
  {#if open}
    <ul id={lid} class="list" role="listbox" aria-label={t("search.suggestions")}>
      {#each list as s, i}
        <li id={`${lid}-${i}`} role="option" aria-selected={i === sel} class:on={i === sel} onpointerdown={(e) => { e.preventDefault(); choose(s); }}>
          <Icon name={s.kind === "category" ? "grid" : "tag"} size={14} />
          <span class="n">{s.name}</span>
          <span class="k">{s.kind === "category" ? t("shop.category") : s.categoryName ?? ""}</span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .sb { position: relative; flex: 1; min-width: 200px; max-width: 460px; }
  .sb > :global(svg) { position: absolute; left: 11px; top: 10px; color: var(--text-3); pointer-events: none; }
  .input { padding-left: 34px; }
  .input::-webkit-search-cancel-button { filter: invert(0.7); }
  .list { position: absolute; z-index: 30; left: 0; right: 0; top: calc(100% + 4px); margin: 0; padding: 4px 0; list-style: none; border-radius: var(--r-s); background: var(--bg-raised); border: 1px solid var(--line-2); box-shadow: var(--shadow-2); }
  li { display: flex; align-items: center; gap: 10px; padding: 7px 12px; cursor: pointer; color: var(--text); font-size: 0.9rem; }
  li :global(svg) { color: var(--text-3); flex: none; }
  li.on, li:hover { background: rgba(255, 255, 255, 0.07); }
  .n { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .k { font-size: 0.76rem; color: var(--text-3); }
</style>
