<script lang="ts">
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

<div class="scrim" transition:fade={{ duration: 180 }} onpointerdown={(e) => { if (e.target === e.currentTarget) onclose?.(); }} role="presentation">
  <div class="modal panel strong ornate {tone}" bind:this={box} role="dialog" aria-modal="true" aria-labelledby={tid} style:max-width={`${width}px`} onkeydown={key} tabindex="-1" transition:scale={{ start: 0.96, duration: 220 }}>
    <header>
      <div>
        {#if eyebrow}<div class="eyebrow">{eyebrow}</div>{/if}
        <h2 id={tid}>{title}</h2>
      </div>
      {#if onclose}<button class="icon-btn" aria-label="Close dialog" onclick={onclose}><Icon name="close" /></button>{/if}
    </header>
    <div class="body">{@render children()}</div>
    {#if actions}<footer>{@render actions()}</footer>{/if}
  </div>
</div>

<style>
  .scrim { position: fixed; inset: 0; z-index: 100; display: grid; place-items: center; padding: 24px; background: radial-gradient(circle at 50% 40%, rgba(20, 12, 6, 0.55), rgba(0, 0, 0, 0.82)); backdrop-filter: blur(5px); }
  .modal { width: 100%; max-height: calc(100vh - 48px); display: flex; flex-direction: column; box-shadow: var(--shadow-2), 0 0 0 1px rgba(0, 0, 0, 0.6), 0 0 80px -20px rgba(255, 140, 50, 0.25); }
  .modal.danger { border-color: rgba(239, 106, 82, 0.45); }
  .modal.warn { border-color: rgba(240, 192, 79, 0.4); }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 20px 22px 8px; }
  h2 { margin: 4px 0 0; font-family: var(--f-display); font-weight: 700; font-size: 1.35rem; letter-spacing: 0.04em; color: var(--gold-50); }
  .body { padding: 6px 22px 16px; overflow-y: auto; color: var(--text-2); font-size: 0.9rem; }
  footer { display: flex; justify-content: flex-end; gap: 10px; padding: 14px 22px 18px; border-top: 1px solid var(--line); flex-wrap: wrap; }
</style>
