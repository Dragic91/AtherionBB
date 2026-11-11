<script lang="ts">
  import type { Page } from "$lib/types";
  let { page, onnav }: { page: Page; onnav: (p: Page) => void } = $props();
  const items: [Page, string][] = [
    ["home", "Home"],
    ["news", "News"],
    ["addons", "Addons"],
    ["setup", "Game folders"],
    ["tools", "Maintenance"],
    ["settings", "Settings"],
  ];
</script>

<nav class="rail" aria-label="Pages">
  {#each items as [id, label] (id)}
    <button class="item" class:on={page === id} aria-current={page === id ? "page" : undefined} onclick={() => onnav(id)}>
      {label}
    </button>
  {/each}
</nav>

<style>
  .rail { display: flex; flex-direction: column; gap: 4px; padding: 16px 10px; background: var(--rail); border-right: 1px solid var(--border); }
  .item { text-align: left; background: none; border: 0; padding: 10px 14px; border-radius: 6px; cursor: pointer; font-family: var(--font-heading); letter-spacing: 0.06em; color: var(--muted); }
  .item:hover { color: var(--text); }
  .item.on { color: var(--bronze); background: var(--panel); }
  .item:last-child { margin-top: auto; }
</style>
