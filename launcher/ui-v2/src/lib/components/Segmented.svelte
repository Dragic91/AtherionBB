<script lang="ts" generics="T extends string">
  let { value, options, label, onchange, disabled = false, size = "md" }: { value: T; options: { value: T; label: string; title?: string }[]; label: string; onchange: (v: T) => void; disabled?: boolean; size?: "sm" | "md" } = $props();
  function key(e: KeyboardEvent) {
    const i = options.findIndex((o) => o.value === value);
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const n = options[(i + (e.key === "ArrowRight" ? 1 : options.length - 1)) % options.length];
      onchange(n.value);
      (e.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>("button")[options.indexOf(n)]?.focus();
    }
  }
</script>

<div class="seg {size}" role="radiogroup" aria-label={label} tabindex="-1" onkeydown={key}>
  {#each options as o}
    <button role="radio" aria-checked={o.value === value} tabindex={o.value === value ? 0 : -1} title={o.title} {disabled} onclick={() => onchange(o.value)}>{o.label}</button>
  {/each}
</div>

<style>
  .seg { display: flex; padding: 3px; gap: 3px; border-radius: 8px; background: rgba(0, 0, 0, 0.45); border: 1px solid var(--line); }
  button { flex: 1; height: 30px; padding: 0 10px; border: 0; border-radius: 6px; background: none; color: var(--text-2); font-size: 0.8rem; font-weight: 650; letter-spacing: 0.03em; white-space: nowrap; transition: all var(--t-fast); }
  .sm button { height: 26px; font-size: 0.76rem; }
  button:hover:not(:disabled) { color: var(--gold-50); background: rgba(255, 220, 160, 0.06); }
  button[aria-checked="true"] { color: #2a1606; background: var(--metal-gold); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px -2px rgba(0, 0, 0, 0.6); text-shadow: 0 1px 0 rgba(255, 240, 200, 0.5); }
  button:disabled { cursor: not-allowed; opacity: 0.6; }
</style>
