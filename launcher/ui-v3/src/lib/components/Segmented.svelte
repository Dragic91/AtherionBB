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
  .seg { display: inline-flex; padding: 2px; gap: 2px; border-radius: var(--r-xs); background: var(--surface); }
  button { flex: 1; height: 30px; padding: 0 14px; border: 0; border-radius: var(--r-xs); background: none; color: var(--text-2); font-size: 0.88rem; font-weight: 600; white-space: nowrap; transition: background var(--t-fast), color var(--t-fast); }
  .sm button { height: 26px; font-size: 0.84rem; }
  button:hover:not(:disabled) { color: var(--text); background: rgba(255, 255, 255, 0.05); }
  button[aria-checked="true"] { color: #fff; background: var(--control-active); }
  button:disabled { cursor: not-allowed; opacity: 0.5; }
</style>
