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
  .lbl { font-size: 0.88rem; color: var(--text); font-weight: 550; }
  .sw {
    position: relative;
    flex: none;
    width: 40px;
    height: 22px;
    margin-top: 1px;
    border-radius: 999px;
    border: 1px solid rgba(228, 178, 99, 0.3);
    background: linear-gradient(180deg, #0b0a09, #1a1714);
    box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.6);
    transition: background var(--t), border-color var(--t);
  }
  .knob {
    position: absolute;
    top: 2px;
    left: 2px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: radial-gradient(circle at 35% 30%, #d9cbb5, #7d715f);
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);
    transition: transform var(--t) var(--ease), background var(--t);
  }
  .sw[aria-checked="true"] { background: linear-gradient(180deg, #6b3d12, #a8692a); border-color: var(--gold-300); box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.4), 0 0 12px -2px rgba(255, 160, 70, 0.6); }
  .sw[aria-checked="true"] .knob { transform: translateX(18px); background: radial-gradient(circle at 35% 30%, #fff4d4, #e0a552); }
</style>
