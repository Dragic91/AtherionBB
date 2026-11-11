<script lang="ts">
  import { app } from "$lib/app.svelte";
  import { fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  const icon = { info: "info", success: "check", warn: "alert", error: "xCircle" } as const;
</script>

<div class="toasts" role="status" aria-live="polite">
  {#each app.toasts as t (t.id)}
    <div class="toast {t.level}" in:fly={{ y: 16, duration: 220 }} out:fly={{ x: 30, duration: 200 }}>
      <Icon name={icon[t.level]} size={16} />{t.text}
    </div>
  {/each}
</div>

<style>
  .toasts { position: fixed; right: 20px; bottom: 44px; z-index: 120; display: grid; gap: 8px; justify-items: end; pointer-events: none; }
  .toast { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: 9px; background: rgba(12, 10, 8, 0.94); border: 1px solid var(--line-strong); color: var(--text); font-size: 0.84rem; box-shadow: var(--shadow-2); max-width: 380px; }
  .toast.success { border-color: rgba(127, 207, 142, 0.45); color: #d6f3db; }
  .toast.warn { border-color: rgba(240, 192, 79, 0.5); color: #fbe7b5; }
  .toast.error { border-color: rgba(239, 106, 82, 0.55); color: #ffd3c9; }
</style>
