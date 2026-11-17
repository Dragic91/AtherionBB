<script lang="ts">
  import { t } from "$lib/i18n";
  // Modal shell: focus trap, Esc to close, returns focus to the opener, scale-in.
  import type { Snippet } from "svelte";
  import { onMount } from "svelte";
  import { fade, scale } from "svelte/transition";
  import Icon from "./Icon.svelte";
  let {
    title,
    onclose,
    children,
    actions,
    width = 520,
    tone = "default",
    eyebrow,
  }: { title: string; onclose?: () => void; children: Snippet; actions?: Snippet; width?: number; tone?: "default" | "danger" | "warn"; eyebrow?: string } = $props();
  let box: HTMLDivElement | undefined = $state();
  const tid = `m-${Math.random().toString(36).slice(2, 8)}`;
  const FOCUSABLE = "button:not([disabled]), input:not([disabled]), select, textarea, a[href], [tabindex]:not([tabindex='-1'])";
  onMount(() => {
    const prev = document.activeElement as HTMLElement | null;
    const first = box?.querySelector<HTMLElement>("[data-autofocus]") ?? box?.querySelector<HTMLElement>(".body " + FOCUSABLE.split(",")[0]) ?? box?.querySelector<HTMLElement>(FOCUSABLE);
    first?.focus();
    return () => prev?.focus?.();
  });
  function key(e: KeyboardEvent) {
    if (e.key === "Escape" && onclose) {
      e.stopPropagation();
      onclose();
    }
    if (e.key !== "Tab" || !box) return;
    const f = [...box.querySelectorAll<HTMLElement>(FOCUSABLE)];
    if (!f.length) return;
    const i = f.indexOf(document.activeElement as HTMLElement);
    if (e.shiftKey && i <= 0) {
      e.preventDefault();
      f[f.length - 1].focus();
    } else if (!e.shiftKey && i === f.length - 1) {
      e.preventDefault();
      f[0].focus();
    }
  }
</script>

<div class="scrim" transition:fade={{ duration: 120 }} onpointerdown={(e) => { if (e.target === e.currentTarget) onclose?.(); }} role="presentation">
  <div class="modal {tone}" bind:this={box} role="dialog" aria-modal="true" aria-labelledby={tid} style:max-width={`${width}px`} onkeydown={key} tabindex="-1" transition:scale={{ start: 0.98, duration: 140 }}>
    <div class="mhead">
      <div>
        {#if eyebrow}<div class="eyebrow">{eyebrow}</div>{/if}
        <h2 id={tid}>{title}</h2>
      </div>
      {#if onclose}<button class="icon-btn" aria-label={t("common.closeDialog")} onclick={onclose}><Icon name="close" /></button>{/if}
    </div>
    <div class="body">{@render children()}</div>
    {#if actions}<footer>{@render actions()}</footer>{/if}
  </div>
</div>

<style>
  .scrim { position: fixed; inset: 0; z-index: 100; display: grid; place-items: center; padding: 24px; background: color-mix(in srgb, var(--scrim) 72%, transparent); }
  .modal { width: 100%; max-height: calc(100vh - 48px); display: flex; flex-direction: column; border-radius: var(--r-s); background: var(--bg-raised); box-shadow: var(--shadow-2); border: 1px solid var(--line); }
  .modal.danger .mhead { box-shadow: inset 0 3px 0 var(--err); }
  .modal.warn .mhead { box-shadow: inset 0 3px 0 var(--warn); }
  .mhead { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 22px 24px 6px; border-radius: var(--r-s) var(--r-s) 0 0; }
  .eyebrow { color: var(--text-3); font-size: 0.76rem; }
  h2 { margin: 2px 0 0; font-size: 1.36rem; font-weight: 700; color: var(--text); }
  .body { padding: 6px 24px 18px; overflow-y: auto; color: var(--text-2); font-size: 0.95rem; }
  footer { display: flex; justify-content: flex-end; gap: 10px; padding: 16px 24px 20px; flex-wrap: wrap; background: var(--bg); border-radius: 0 0 var(--r-s) var(--r-s); }
  footer :global(.btn) { --h: 36px; }
</style>
