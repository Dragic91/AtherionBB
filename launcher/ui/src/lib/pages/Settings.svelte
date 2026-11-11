<script lang="ts">
  // Settings are sanitised in Rust on load and on save (LAUNCHER.md §2.8); the UI shows what
  // the shell actually stored.
  import { untrack } from "svelte";
  import { settingsSave, type Settings } from "$lib/bridge";

  let {
    settings,
    issues,
    configDir,
    logDir,
    onsaved,
  }: {
    settings: Settings;
    issues: string[];
    configDir: string;
    logDir: string;
    onsaved: (s: Settings) => void;
  } = $props();

  // The form edits a copy taken once; after saving it is replaced with what Rust stored.
  let draft = $state<Settings>(untrack(() => ({ ...settings })));
  let message = $state("");
  let saving = $state(false);

  async function save() {
    saving = true;
    message = "";
    try {
      const stored = await settingsSave($state.snapshot(draft) as Settings);
      draft = { ...stored };
      onsaved(stored);
      message = "Saved.";
    } catch (e) {
      const err = e as { message?: string };
      message = `Not saved: ${err.message ?? String(e)}`;
    } finally {
      saving = false;
    }
  }
</script>

<h2>Settings</h2>
{#if issues.length}
  <div class="notice" role="status">Some stored settings were invalid and reset to defaults: {issues.join(", ")}</div>
{/if}
<form
  onsubmit={(e) => {
    e.preventDefault();
    save();
  }}
>
  <label class="row"><span>After the game starts</span>
    <select bind:value={draft.launchBehavior}>
      <option value="close">close</option>
      <option value="minimize">minimize</option>
      <option value="tray">tray</option>
      <option value="keep-open">keep-open</option>
    </select>
  </label>
  <label class="row"><span>Release channel</span>
    <select bind:value={draft.channel}>
      <option value="stable">stable</option>
      <option value="test">test</option>
    </select>
  </label>
  <label class="row"><span>Parallel downloads (1–8)</span>
    <input type="number" min="1" max="8" bind:value={draft.maxParallelDownloads} />
  </label>
  <label class="row"><span>Update check interval (minutes, 15–1440)</span>
    <input type="number" min="15" max="1440" bind:value={draft.checkIntervalMinutes} />
  </label>
  <label class="row"><span>Reduced motion</span>
    <select bind:value={draft.reducedMotion}>
      <option value="system">system</option>
      <option value="on">on</option>
      <option value="off">off</option>
    </select>
  </label>
  <label class="row"><span>UI scale (0.8–1.5)</span>
    <input type="number" min="0.8" max="1.5" step="0.05" bind:value={draft.uiScale} />
  </label>
  <label class="row"><span>Ascension HD patches</span><input type="checkbox" bind:checked={draft.ascensionHdPatches} /></label>
  <label class="row"><span>Fix stale realmlist in Config.wtf</span><input type="checkbox" bind:checked={draft.fixConfigRealmlist} /></label>
  <label class="row"><span>Clear cache on launch</span><input type="checkbox" bind:checked={draft.clearCacheOnLaunch} /></label>
  <label class="row"><span>Check for updates automatically</span><input type="checkbox" bind:checked={draft.autoCheckUpdates} /></label>
  <label class="row"><span>Log level</span>
    <select bind:value={draft.logLevel}>
      <option value="info">info</option>
      <option value="debug">debug</option>
      <option value="trace">trace</option>
    </select>
  </label>
  <div class="actions">
    <button type="submit" disabled={saving}>Save</button>
    <span class="muted" aria-live="polite">{message}</span>
  </div>
</form>
<p class="muted mono">settings: {configDir} · logs: {logDir}</p>

<style>
  form { max-width: 680px; }
  .row { display: grid; grid-template-columns: 1fr 200px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--border); }
  select, input[type="number"] { background: var(--panel); border: 1px solid var(--border); border-radius: 6px; padding: 6px; }
  input[type="checkbox"] { justify-self: start; width: 18px; height: 18px; accent-color: var(--rune); }
  .actions { display: flex; gap: 12px; align-items: center; padding: 14px 0; }
  button { background: var(--bronze); color: var(--bg); border: 0; border-radius: 6px; padding: 8px 18px; cursor: pointer; font-weight: 600; }
  .notice { border: 1px solid var(--warn); color: var(--warn); border-radius: 6px; padding: 8px 12px; margin-bottom: 12px; font-size: 14px; }
</style>
