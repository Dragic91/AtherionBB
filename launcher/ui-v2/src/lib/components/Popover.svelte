<script lang="ts">
  // Accessible dropdown: button + panel. Esc / outside click close; focus returns to the trigger.
  import type { Snippet } from "svelte";
  import { fly } from "svelte/transition";
  let {
    label,
    trigger,
    children,
    align = "right",
    width = 260,
    up = false,
    buttonClass = "icon-btn",
    open = $bindable(false),
    textTrigger = false,
  }: {
    label: string;
    trigger: Snippet;
    children: Snippet<[() => void]>;
    align?: "left" | "right";
    width?: number;
    up?: boolean;
    buttonClass?: string;
    open?: boolean;
    /** trigger shows visible text: use it as the accessible name (WCAG 2.5.3) and keep label as a tooltip */
    textTrigger?: boolean;
  } = $props();
  let root: HTMLDivElement | undefined = $state();
  let btn: HTMLButtonElement | undefined = $state();
  const close = () => {
    open = false;
    btn?.focus();
  };
  function onDoc(e: PointerEvent) {
    if (open && root && !root.contains(e.target as Node)) open = false;
  }
  function onKey(e: KeyboardEvent) {
    if (open && e.key === "Escape") {
      e.stopPropagation();
      close();
    }
  }
</script>

<svelte:document onpointerdown={onDoc} />

<div class="pop" bind:this={root} onkeydown={onKey} role="presentation">
  <button bind:this={btn} class={buttonClass} aria-label={textTrigger ? undefined : label} title={label} aria-haspopup="true" aria-expanded={open} onclick={() => (open = !open)}>
    {@render trigger()}
  </button>
  {#if open}
    <div class="panel strong menu" class:up style:width={`${width}px`} style:right={align === "right" ? "0" : "auto"} style:left={align === "left" ? "0" : "auto"} transition:fly={{ y: up ? 6 : -6, duration: 160 }}>
      {@render children(close)}
    </div>
  {/if}
</div>

<style>
  .pop { position: relative; }
  .menu {
    position: absolute;
    top: calc(100% + 8px);
    z-index: 60;
    padding: 6px;
    border-radius: var(--radius);
    box-shadow: var(--shadow-2);
  }
  .menu.up { top: auto; bottom: calc(100% + 8px); }
  .menu :global(.mi) {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    padding: 9px 10px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--text);
    text-align: left;
    font-size: 0.86rem;
  }
  .menu :global(.mi:hover), .menu :global(.mi:focus-visible) { background: rgba(255, 220, 160, 0.09); color: var(--gold-50); }
  .menu :global(.mi[aria-checked="true"]) { color: var(--gold-100); }
  .menu :global(.mi .grow) { flex: 1; }
  .menu :global(.mi-sep) { height: 1px; margin: 5px 4px; background: var(--line); }
  .menu :global(.mi-head) { padding: 8px 10px 4px; font-size: 0.68rem; letter-spacing: 0.18em; text-transform: uppercase; color: var(--text-3); font-weight: 700; }
</style>
