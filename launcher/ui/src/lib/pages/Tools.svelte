<script lang="ts">
  // Maintenance: verify / repair / rollback / cache / foreign MPQs / WTF backup / diagnostics /
  // autostart. Functional only (ui-v2 owns the design); logic in $lib/engine.
  import {
    app,
    asError,
    client,
    diagnostics,
    engine,
    settings,
    snapshot,
    type CheckResult,
    type ForeignReport,
    type VerifyReport,
  } from "$lib/engine";

  let out = $state("");
  let verify = $state<VerifyReport | null>(null);
  let repairPlan = $state<CheckResult | null>(null);
  let foreign = $state<ForeignReport | null>(null);

  async function run(label: string, f: () => Promise<unknown>) {
    out = `${label}…`;
    try {
      const r = await f();
      out = `${label}: ${typeof r === "string" ? r : JSON.stringify(r ?? "ok")}`;
    } catch (e) {
      const er = asError(e);
      out = `${label} failed: ${er.code}: ${er.message}`;
    }
  }
</script>

<h2>Maintenance</h2>
<p class="muted">Profile: {$settings?.activeProfile} · {$snapshot?.profiles.find((p) => p.id === $settings?.activeProfile)?.installedVersion ?? "not installed"}</p>

<div class="grid">
  <button onclick={() => run("Verify", async () => (verify = await engine.verify()))}>Verify files</button>
  <button onclick={() => run("Repair plan", async () => (repairPlan = await engine.check(undefined, "repair")))}>Repair…</button>
  {#if repairPlan}
    <button onclick={() => run("Repair", () => engine.repair())}>
      Confirm repair ({repairPlan.add.length + repairPlan.replace.length} files, restores renamed patches and replaced DLLs)
    </button>
  {/if}
  <button onclick={() => run("Roll back", () => engine.rollbackPrevious())}>Roll back to previous version</button>
  <button onclick={() => run("Unpin", () => engine.unpin())}>Follow channel again</button>
  <button onclick={() => run("Clear cache", () => client.clearCache())}>Clear WDB cache</button>
  <button onclick={() => run("Foreign MPQs", async () => (foreign = await client.foreignScan()))}>Scan foreign MPQs</button>
  <button onclick={() => run("WTF backup", () => client.wtfBackup())}>Back up WTF</button>
  <button onclick={() => run("Diagnostics", () => diagnostics.export())}>Export diagnostics</button>
  <button onclick={() => run("Summary", () => diagnostics.summary())}>Diagnostics summary</button>
  <button onclick={() => run("Start with Windows", () => app.autostartSet(!$settings?.startWithWindows, true))}>
    {$settings?.startWithWindows ? "Disable" : "Enable"} start with Windows
  </button>
  <button onclick={() => app.openFolder("profile")}>Open game folder</button>
  <button onclick={() => app.openFolder("screenshots")}>Open screenshots</button>
</div>

<pre class="out" aria-live="polite">{out}</pre>
{#if verify}
  <p class={verify.ok ? "ok" : "err"}>Verify {verify.version}: {verify.files} files, {verify.missing.length} missing, {verify.modified.length} modified, {verify.foreign.archives.length} foreign MPQs ({verify.elapsedMs} ms)</p>
{/if}
{#if foreign}
  {#each foreign.archives as a (a.path)}
    <p class={a.overridesDbc ? "err" : "muted"}>
      {a.path} {a.overridesDbc ? `overrides ${a.dbcEntries?.length} client data files; the server will disagree` : a.error ?? "no DBC overrides"}
      {#if a.overridesDbc}<button onclick={() => run("Disable", () => client.foreignDisable(a.path))}>Disable</button>{/if}
    </p>
  {/each}
{/if}

<style>
  .grid { display: flex; flex-wrap: wrap; gap: 8px; }
  .out { white-space: pre-wrap; max-height: 220px; overflow: auto; }
  .ok { color: var(--ok); }
  .err { color: var(--err); }
</style>
