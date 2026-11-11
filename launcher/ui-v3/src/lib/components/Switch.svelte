<script lang="ts">
  import { sfx } from "$lib/sound";
  let { checked = $bindable(false), label, hint, disabled = false, onchange, id, hideLabel = false }: { checked?: boolean; label: string; hint?: string; disabled?: boolean; onchange?: (v: boolean) => void; id?: string; hideLabel?: boolean } = $props();
  const hid = `sw-${Math.random().toString(36).slice(2, 8)}`;
</script>

<div class="sw-row" class:disabled>
  <button
    {id}
    class="sw"
    role="switch"
    aria-checked={checked}
    aria-label={label}
    aria-describedby={hint ? hid : undefined}
    {disabled}
    onclick={() => {
      checked = !checked;
      sfx("toggle", 0.2);
      onchange?.(checked);
    }}><span class="knob"></span></button>
  {#if !hideLabel}<div class="txt">
    <span class="lbl">{label}</span>
    {#if hint}<span class="hint" id={hid}>{hint}</span>{/if}
  </div>{/if}
</div>

<style>
  .sw-row { display: flex; align-items: flex-start; gap: 12px; }
  .sw-row.disabled { opacity: 0.5; }
  .txt { display: grid; gap: 1px; min-width: 0; }
  .lbl { font-size: 0.95rem; color: var(--text); }
  .sw { position: relative; flex: none; width: 38px; height: 20px; margin-top: 1px; padding: 0; border-radius: 10px; border: 0; background: var(--control-active); transition: background var(--t); }
  .knob { position: absolute; top: 3px; left: 3px; width: 14px; height: 14px; border-radius: 50%; background: #fff; transition: transform var(--t) var(--ease); }
  .sw[aria-checked="true"] { background: var(--accent); }
  .sw[aria-checked="true"] .knob { transform: translateX(18px); }
</style>
