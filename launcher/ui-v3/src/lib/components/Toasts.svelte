<script lang="ts">
  import { app } from "$lib/app.svelte";
  import { fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  const icon = { info: "info", success: "check", warn: "alert", error: "xCircle" } as const;
</script>

<div class="toasts" role="status" aria-live="polite">
  {#each app.toasts as t (t.id)}
    <div class="toast {t.level}" in:fly={{ y: 8, duration: app.reducedMotion ? 0 : 160 }} out:fly={{ y: 8, duration: 120 }}>
      <Icon name={icon[t.level]} size={17} />{t.text}
    </div>
  {/each}
</div>

<style>
  .toasts { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); z-index: 120; display: grid; gap: 8px; justify-items: center; pointer-events: none; }
  .toast { display: flex; align-items: center; gap: 10px; padding: 10px 16px; border-radius: var(--r-s); background: var(--surface-2); color: var(--text); font-size: 0.92rem; box-shadow: var(--shadow-2); max-width: 460px; }
  .toast :global(svg) { color: var(--accent); flex: none; }
  .toast.success :global(svg) { color: var(--ok); }
  .toast.warn :global(svg) { color: var(--warn); }
  .toast.error :global(svg) { color: var(--err); }
</style>
