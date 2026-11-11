<script lang="ts">
  // Mock-only state switcher (Ctrl+Shift+D or the "Mock" pill). Not rendered with the real engine.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import Icon from "./Icon.svelte";
  let open = $state(false);
  function key(e: KeyboardEvent) {
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "d") {
      open = !open;
      e.preventDefault();
    }
  }
  function set(s: engine.Scenario) {
    engine.mockControl.setScenario(s);
    if (s === "signed-out") app.session = null;
    else if (!app.session) void engine.authSession().then((x) => (app.session = x));
  }
</script>

<svelte:window onkeydown={key} />

{#if engine.IS_MOCK && !app.freeze}
  <button class="pill" aria-expanded={open} onclick={() => (open = !open)} title="Mock engine states (Ctrl+Shift+D)"><Icon name="spark" size={13} />Mock</button>
  {#if open}
    <div class="dp" role="dialog" aria-label="Mock engine states">
      <div class="eyebrow">Engine state</div>
      <div class="grid">
        {#each engine.scenarios as s}<button class="chip" onclick={() => set(s)}>{s}</button>{/each}
      </div>
      <div class="eyebrow">Events</div>
      <div class="grid">
        <button class="chip" onclick={() => engine.simulateGameExit(0)}>game exit</button>
        <button class="chip" onclick={() => engine.simulateGameExit(132)}>game crash</button>
        <button class="chip" onclick={() => (app.wizardOpen = true)}>wizard</button>
        <button class="chip" onclick={() => (app.dialog = { kind: "launch-prompt" })}>first-Play prompt</button>
        <button class="chip" onclick={() => (app.dialog = { kind: "close-prompt" })}>close prompt</button>
        <button class="chip" onclick={() => (app.dialog = { kind: "error", error: { code: "BB-DISK-FULL", message: "Needs 1.2 GB more on D:." } })}>error dialog</button>
      </div>
    </div>
  {/if}
{/if}

<style>
  .pill { position: fixed; left: 8px; bottom: 6px; z-index: 110; display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: var(--r-xs); border: 1px dashed var(--outline); background: var(--bg); color: var(--text-3); font-size: 0.72rem; }
  .pill:hover { color: var(--text); }
  .dp { position: fixed; left: 8px; bottom: 34px; z-index: 110; width: 340px; padding: 14px; display: grid; gap: 8px; background: var(--surface); border-radius: var(--r-s); box-shadow: var(--shadow-2); }
  .grid { display: flex; flex-wrap: wrap; gap: 6px; }
  .grid .chip { height: 24px; font-size: 0.76rem; padding: 0 9px; }
</style>
