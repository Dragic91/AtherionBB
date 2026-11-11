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
    <div class="dp panel strong" role="dialog" aria-label="Mock engine states">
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
  .pill { position: fixed; left: 10px; bottom: 36px; z-index: 110; display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px; border: 1px dashed var(--line-strong); background: rgba(0, 0, 0, 0.6); color: var(--text-3); font-size: 0.68rem; }
  .pill:hover { color: var(--gold-100); }
  .dp { position: fixed; left: 10px; bottom: 64px; z-index: 110; width: 340px; padding: 14px; display: grid; gap: 8px; box-shadow: var(--shadow-2); }
  .grid { display: flex; flex-wrap: wrap; gap: 6px; }
  .grid .chip { height: 24px; font-size: 0.72rem; padding: 0 9px; }
</style>
