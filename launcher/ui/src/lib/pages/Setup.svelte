<script lang="ts">
  // First-run wizard (LAUNCHER.md §2.2): feed + token, then adopt / manage in place / full install.
  // Functional only; the visual design is ui-v2's job. All logic is in $lib/engine.
  import { onMount } from "svelte";
  import { app, asError, feed, wizard, saveSettings, settings, type FolderReport, type ProfileId } from "$lib/engine";

  let feedUrl = $state("");
  let token = $state("");
  let feedMsg = $state("");
  let profile = $state<ProfileId>("pristine");
  let mode = $state<"adopt" | "in-place" | "full">("adopt");
  let source = $state("");
  let target = $state("");
  let clients = $state<string[]>([]);
  let report = $state<FolderReport | null>(null);
  let sourceReport = $state<FolderReport | null>(null);
  let msg = $state("");

  onMount(async () => {
    try {
      const d = await wizard.detectClients();
      clients = d.clients;
      source = d.clients[0] ?? "";
      target = d.suggested[profile];
      feedUrl = $settings?.feedUrl ?? "";
    } catch (e) {
      msg = asError(e).message;
    }
  });

  async function saveFeed() {
    feedMsg = "";
    try {
      await saveSettings({ feedUrl });
      if (token) await feed.tokenSet(token);
      token = "";
      const st = await feed.status();
      feedMsg = st.ok ? `Feed OK: release ${st.release?.version} (${st.release?.channel}), signature verified` : `Feed error: ${st.error?.code} ${st.error?.message}`;
    } catch (e) {
      feedMsg = asError(e).message;
    }
  }

  async function probe() {
    msg = "";
    report = await wizard.probeFolder(target, mode === "in-place" ? "in-place" : "new");
    sourceReport = mode === "adopt" && source ? await wizard.probeFolder(source, "source") : null;
  }

  async function create() {
    msg = "";
    try {
      await wizard.createProfile(profile, mode === "in-place" ? source : target, mode, mode === "adopt" ? source : undefined);
      msg = "Started. Progress shows on the Home page.";
    } catch (e) {
      const er = asError(e);
      msg = `${er.code}: ${er.message}`;
    }
  }
</script>

<h2>Game folders</h2>
<section>
  <h3>1. Update feed</h3>
  <label class="row"><span>Feed URL</span><input bind:value={feedUrl} placeholder="http://127.0.0.1:8380/" /></label>
  <label class="row"><span>Device token</span><input type="password" bind:value={token} placeholder="(stored with DPAPI)" autocomplete="off" /></label>
  <button onclick={saveFeed}>Save and test</button>
  <p class="muted" aria-live="polite">{feedMsg}</p>
</section>
<section>
  <h3>2. Client</h3>
  <label class="row"><span>Profile</span>
    <select bind:value={profile}><option value="pristine">Standard</option><option value="hd">Ultra-HD</option></select>
  </label>
  <label class="row"><span>Source</span>
    <select bind:value={mode}>
      <option value="adopt">Adopt an existing client (read only, hard links)</option>
      <option value="in-place">Manage an existing folder in place</option>
      <option value="full">Full install from the feed</option>
    </select>
  </label>
  {#if mode !== "full"}
    <label class="row"><span>Existing client</span><input bind:value={source} list="clients" /></label>
    <datalist id="clients">{#each clients as c (c)}<option value={c}></option>{/each}</datalist>
  {/if}
  {#if mode !== "in-place"}
    <label class="row"><span>New profile folder</span><input bind:value={target} /></label>
  {/if}
  <button onclick={probe}>Check folders</button>
  <button onclick={create}>Install</button>
  {#each [report, sourceReport] as r, i (i)}
    {#if r}
      <p class={r.ok ? "ok" : "err"}>{r.path}: {r.ok ? "OK" : r.problems.map((p) => p.message).join("; ")}
        {#if r.ok}({r.contents}{r.hardLinks ? ", hard links" : ""}{r.freeBytes ? `, ${Math.round(r.freeBytes / 1e9)} GB free` : ""}){/if}</p>
    {/if}
  {/each}
  <p class="muted" aria-live="polite">{msg}</p>
  <button class="link" onclick={() => app.openFolder("logs")}>Open launcher logs</button>
</section>

<style>
  section { margin-bottom: 20px; }
  .row { display: grid; grid-template-columns: 180px 1fr; gap: 10px; margin: 6px 0; align-items: center; }
  .ok { color: var(--ok); }
  .err { color: var(--err); }
</style>
