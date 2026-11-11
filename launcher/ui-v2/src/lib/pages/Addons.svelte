<script lang="ts">
  // Add-ons = signed manifest components (§2.10): per client profile, add-on profiles, update all,
  // dependency resolution, conflict/outdated warnings; user add-ons listed read-only.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { AddonProfile, AddonUpdateInfo, Component, UserAddon } from "$lib/engine";
  import { bytes } from "$lib/format";
  import { onMount } from "svelte";
  import { fly } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Switch from "$lib/components/Switch.svelte";

  let comps = $state<Component[] | null>(null);
  let user = $state<UserAddon[]>([]);
  let updates = $state<AddonUpdateInfo[]>([]);
  let profiles = $state<AddonProfile[]>([]);
  let want = $state<Set<string>>(new Set());
  let cat = $state("All");
  let applying = $state(false);
  let newProfile = $state("");

  async function load() {
    const p = app.settings?.activeProfile ?? "pristine";
    [comps, user, updates, profiles] = await Promise.all([engine.componentsGet(p), engine.userAddonsGet(), engine.addonUpdatesGet(), engine.addonProfilesGet()]);
    want = new Set(comps.filter((c) => c.enabled).map((c) => c.id));
  }
  onMount(load);

  const cats = $derived(["All", ...new Set((comps ?? []).map((c) => c.category))]);
  const shown = $derived((comps ?? []).filter((c) => cat === "All" || c.category === cat));
  const changes = $derived((comps ?? []).filter((c) => c.enabled !== want.has(c.id)));
  const userFolders = $derived(new Set(user.map((u) => u.folder.toLowerCase())));
  const conflict = (c: Component) => userFolders.has(c.title.toLowerCase());
  const upd = (c: Component) => updates.find((u) => u.id === c.id);
  const neededBy = (id: string) => (comps ?? []).filter((c) => want.has(c.id) && c.dependsOn.includes(id));

  function toggle(c: Component, on: boolean) {
    const s = new Set(want);
    if (on) {
      s.add(c.id);
      c.dependsOn.forEach((d) => s.add(d)); // pull dependencies in
    } else {
      if (neededBy(c.id).length) {
        app.toast("warn", `${c.title} is needed by ${neededBy(c.id).map((x) => x.title).join(", ")}`);
        want = new Set(want);
        return;
      }
      s.delete(c.id);
    }
    want = s;
  }
  async function apply() {
    applying = true;
    comps = await engine.componentsSet([...want]);
    applying = false;
    app.toast("success", `${changes.length || "All"} add-on change(s) applied`);
    await load();
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">{app.settings?.activeProfile === "hd" ? "Ultra-HD" : "Standard"} profile</div>
      <h1 class="h-display">Add-ons</h1>
      <p>Signed with every release and installed by the same safe engine as the game. Your own add-ons are never touched.</p>
    </div>
    <div class="toolbar">
      {#if updates.length}
        <button class="btn gold" onclick={async () => { await engine.addonsUpdateAll(); updates = []; app.toast("success", "All add-ons updated"); }}><Icon name="download" size={15} />Update all ({updates.length})</button>
      {/if}
      <button class="btn" onclick={() => engine.openFolder("addons")}><Icon name="folder" size={15} />Open AddOns folder</button>
    </div>
  </header>

  <section class="panel pad profiles" aria-labelledby="aph">
    <div class="ph">
      <h2 class="h-section" id="aph">Add-on profiles</h2>
      <span class="dim small">One click swaps your whole add-on set — e.g. levelling vs. raiding.</span>
    </div>
    <div class="plist">
      {#each profiles as p}
        <button class="prof" aria-pressed={p.active} onclick={async () => { profiles = await engine.addonProfileApply(p.id); await load(); app.toast("success", `Add-on profile “${p.name}” applied`); }}>
          <b>{p.name}</b><span>{p.components.length} add-ons</span>
        </button>
      {/each}
      <form class="newp" onsubmit={async (e) => { e.preventDefault(); if (!newProfile.trim()) return; profiles = await engine.addonProfileSave(newProfile.trim(), [...want]); newProfile = ""; }}>
        <label class="sr-only" for="np">New add-on profile name</label>
        <input id="np" class="input" placeholder="Save current as…" bind:value={newProfile} />
        <button class="btn" aria-label="Save add-on profile"><Icon name="plus" size={15} /></button>
      </form>
    </div>
  </section>

  <div class="toolbar" role="group" aria-label="Category">
    {#each cats as c}<button class="chip" aria-pressed={cat === c} onclick={() => (cat = c)}>{c}</button>{/each}
  </div>

  <div class="grid">
    {#if !comps}
      {#each Array(6) as _}<div class="skel a-skel"></div>{/each}
    {/if}
    {#each shown as c (c.id)}
      <article class="addon panel" class:on={want.has(c.id)}>
        <div class="at">
          <div class="an">
            <h3>{c.title}</h3>
            <span class="meta">{c.category} · v{c.version} · {bytes(c.sizeBytes)}</span>
          </div>
          {#if c.core}
            <span class="req" title="Required by this release"><Icon name="lock" size={12} />Required</span>
          {:else}
            <Switch hideLabel label={`Enable ${c.title}`} checked={want.has(c.id)} onchange={(v) => toggle(c, v)} />
          {/if}
        </div>
        <p>{c.description}</p>
        <div class="flags">
          {#if upd(c)}<span class="flag up"><Icon name="download" size={12} />Update {upd(c)?.from} → {upd(c)?.to}</span>{/if}
          {#if c.dependsOn.length}<span class="flag"><Icon name="puzzle" size={12} />Needs {c.dependsOn.map((d) => comps?.find((x) => x.id === d)?.title ?? d).join(", ")}</span>{/if}
          {#if conflict(c)}<span class="flag bad"><Icon name="alert" size={12} />A folder named “{c.title}” already exists</span>{/if}
        </div>
      </article>
    {/each}
  </div>

  <section class="panel pad" aria-labelledby="yah">
    <div class="section-head"><h2 class="h-section" id="yah">Your add-ons</h2><div class="rule-flex"></div><span class="dim small">read-only · kept on every update</span></div>
    <table class="data">
      <thead><tr><th>Folder</th><th>Title</th><th>Version</th><th>Notes</th></tr></thead>
      <tbody>
        {#each user as u}
          <tr><td class="mono">{u.folder}</td><td>{u.title}</td><td class="num">{u.version}</td><td class="dim">{u.notes}</td></tr>
        {/each}
      </tbody>
    </table>
  </section>

  {#if changes.length}
    <div class="applybar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label="Pending add-on changes">
      <Icon name="puzzle" size={18} />
      <span><b>{changes.length} change{changes.length > 1 ? "s" : ""}</b> · {changes.map((c) => `${want.has(c.id) ? "+" : "−"} ${c.title}`).join(", ")}</span>
      <span class="grow"></span>
      <button class="btn ghost" onclick={() => (want = new Set((comps ?? []).filter((c) => c.enabled).map((c) => c.id)))}>Discard</button>
      <button class="btn gold" disabled={applying || app.engine?.play === "GameRunning"} onclick={apply}>{applying ? "Applying…" : "Apply changes"}</button>
    </div>
  {/if}
</div>

<style>
  .small { font-size: 0.76rem; }
  .profiles { display: grid; gap: 12px; }
  .ph { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
  .plist { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .prof { display: grid; padding: 8px 16px; border-radius: 9px; border: 1px solid var(--line); background: rgba(255, 230, 180, 0.03); text-align: left; color: var(--text-3); font-size: 0.72rem; }
  .prof b { color: var(--text); font-size: 0.88rem; }
  .prof[aria-pressed="true"] { border-color: var(--gold-300); background: linear-gradient(180deg, rgba(228, 178, 99, 0.16), rgba(228, 178, 99, 0.04)); }
  .prof[aria-pressed="true"] b { color: var(--gold-50); }
  .newp { display: flex; gap: 6px; margin-left: auto; }
  .newp .input { width: 170px; height: 36px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
  .a-skel { height: 130px; border-radius: var(--radius-l); }
  .addon { padding: 14px 16px; display: grid; gap: 8px; align-content: start; transition: border-color var(--t); }
  .addon.on { border-color: rgba(228, 178, 99, 0.38); background: linear-gradient(180deg, rgba(228, 178, 99, 0.07), var(--glass)); }
  .at { display: flex; justify-content: space-between; gap: 10px; }
  h3 { margin: 0; font-size: 0.98rem; color: var(--gold-50); font-weight: 700; }
  .meta { font-size: 0.72rem; color: var(--text-3); }
  p { margin: 0; font-size: 0.82rem; color: var(--text-2); line-height: 1.45; }
  .req { display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 8px; border-radius: 999px; font-size: 0.68rem; font-weight: 700; color: var(--gold-200); border: 1px solid var(--line-strong); white-space: nowrap; }
  .flags { display: flex; gap: 6px; flex-wrap: wrap; }
  .flag { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; font-size: 0.7rem; color: var(--text-2); background: rgba(255, 255, 255, 0.04); border: 1px solid var(--line-cold); }
  .flag.up { color: var(--ember-200); border-color: rgba(255, 138, 61, 0.35); }
  .flag.bad { color: #ffc2b5; border-color: rgba(239, 106, 82, 0.4); }
  .applybar { position: sticky; bottom: 12px; display: flex; align-items: center; gap: 12px; padding: 10px 12px 10px 16px; font-size: 0.86rem; color: var(--text-2); border-color: var(--line-strong); box-shadow: var(--shadow-2), 0 0 30px -10px rgba(255, 150, 60, 0.4); }
  .applybar b { color: var(--gold-50); }
  .applybar > span:nth-child(2) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .grow { flex: 1; }
</style>
