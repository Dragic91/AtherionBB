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
    <div class="menu" class:up style:width={`${width}px`} style:right={align === "right" ? "0" : "auto"} style:left={align === "left" ? "0" : "auto"} transition:fly={{ y: up ? 4 : -4, duration: 120 }}>
      {@render children(close)}
    </div>
  {/if}
</div>

<style>
  .pop { position: relative; }
  .menu {
    position: absolute;
    top: calc(100% + 6px);
    z-index: 60;
    padding: 6px 0;
    border-radius: var(--r-s);
    background: var(--surface);
    box-shadow: var(--shadow-2);
    border: 1px solid var(--line);
  }
  .menu.up { top: auto; bottom: calc(100% + 6px); }
</style>
