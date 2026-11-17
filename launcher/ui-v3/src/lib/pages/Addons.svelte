<script lang="ts">
  import { t, tn } from "$lib/i18n";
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
        app.toast("warn", t("addons.neededBy", { name: c.title, list: neededBy(c.id).map((x) => x.title).join(", ") }));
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
    app.toast("success", changes.length ? tn("addons.applied", changes.length) : t("addons.appliedAll"));
    await load();
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">{t("addons.profile", { profile: app.settings?.activeProfile === "hd" ? t("profile.hd") : t("profile.std") })}</div>
      <h1 class="h-display">{t("page.addons")}</h1>
      <p>{t("addons.intro")}</p>
    </div>
    <div class="toolbar">
      {#if updates.length}
        <button class="btn gold" onclick={async () => { await engine.addonsUpdateAll(); updates = []; app.toast("success", t("addons.allUpdated")); }}><Icon name="download" size={15} />{t("addons.updateAll", { n: updates.length })}</button>
      {/if}
      <button class="btn" onclick={() => engine.openFolder("addons")}><Icon name="folder" size={15} />{t("addons.openFolder")}</button>
    </div>
  </header>

  <section class="panel pad profiles" aria-labelledby="aph">
    <div class="ph">
      <h2 class="h-section" id="aph">{t("addons.profiles")}</h2>
      <span class="dim small">{t("addons.profilesHint")}</span>
    </div>
    <div class="plist">
      {#each profiles as p}
        <button class="prof" aria-pressed={p.active} onclick={async () => { profiles = await engine.addonProfileApply(p.id); await load(); app.toast("success", t("addons.profileApplied", { name: p.name })); }}>
          <b>{p.name}</b><span>{tn("addons.count", p.components.length)}</span>
        </button>
      {/each}
      <form class="newp" onsubmit={async (e) => { e.preventDefault(); if (!newProfile.trim()) return; profiles = await engine.addonProfileSave(newProfile.trim(), [...want]); newProfile = ""; }}>
        <label class="sr-only" for="np">{t("addons.newProfile")}</label>
        <input id="np" class="input" placeholder={t("addons.saveAs")} bind:value={newProfile} />
        <button class="btn" aria-label={t("addons.saveProfile")}><Icon name="plus" size={15} /></button>
      </form>
    </div>
  </section>

  <div class="toolbar" role="group" aria-label={t("shop.category")}>
    {#each cats as c}<button class="chip" aria-pressed={cat === c} onclick={() => (cat = c)}>{c === "All" ? t("browse.ownAll") : c}</button>{/each}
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
            <span class="req" title={t("addons.requiredTip")}><Icon name="lock" size={12} />{t("addons.required")}</span>
          {:else}
            <Switch hideLabel label={t("addons.enable", { name: c.title })} checked={want.has(c.id)} onchange={(v) => toggle(c, v)} />
          {/if}
        </div>
        <p>{c.description}</p>
        <div class="flags">
          {#if upd(c)}<span class="flag up"><Icon name="download" size={12} />{t("play.update")} {upd(c)?.from} → {upd(c)?.to}</span>{/if}
          {#if c.dependsOn.length}<span class="flag"><Icon name="puzzle" size={12} />{t("addons.needs")} {c.dependsOn.map((d) => comps?.find((x) => x.id === d)?.title ?? d).join(", ")}</span>{/if}
          {#if conflict(c)}<span class="flag bad"><Icon name="alert" size={12} />{t("addons.conflict", { name: c.title })}</span>{/if}
        </div>
      </article>
    {/each}
  </div>

  <section class="panel pad" aria-labelledby="yah">
    <div class="section-head"><h2 class="h-section" id="yah">{t("addons.yours")}</h2><span class="dim small">{t("addons.yoursHint")}</span></div>
    <table class="data">
      <thead><tr><th>{t("addons.folder")}</th><th>{t("addons.title")}</th><th>{t("addons.version")}</th><th>{t("addons.notes")}</th></tr></thead>
      <tbody>
        {#each user as u}
          <tr><td class="mono">{u.folder}</td><td>{u.title}</td><td class="num">{u.version}</td><td class="dim">{u.notes}</td></tr>
        {/each}
      </tbody>
    </table>
  </section>

  {#if changes.length}
    <div class="applybar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label={t("addons.pending")}>
      <Icon name="puzzle" size={18} />
      <span><b>{tn("addons.changes", changes.length)}</b> · {changes.map((c) => `${want.has(c.id) ? "+" : "−"} ${c.title}`).join(", ")}</span>
      <span class="grow"></span>
      <button class="btn ghost" onclick={() => (want = new Set((comps ?? []).filter((c) => c.enabled).map((c) => c.id)))}>{t("addons.discard")}</button>
      <button class="btn gold" disabled={applying || app.engine?.play === "GameRunning"} onclick={apply}>{applying ? t("play.applying") : t("addons.apply")}</button>
    </div>
  {/if}
</div>

<style>
  .small { font-size: 0.84rem; }
  .profiles { display: grid; gap: 12px; }
  .ph { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
  .plist { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .prof { display: grid; padding: 8px 16px; border-radius: var(--r-xs); border: 1px solid transparent; background: var(--control); text-align: left; color: var(--text-2); font-size: 0.8rem; }
  .prof:hover { background: var(--control-hover); }
  .prof b { font-family: var(--f-head); color: var(--text); font-size: 0.94rem; }
  .prof[aria-pressed="true"] { border-color: var(--accent); background: var(--accent-tint); }
  .newp { display: flex; gap: 6px; margin-left: auto; }
  .newp .input { width: 180px; }
  .newp .btn { --h: 36px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
  .a-skel { height: 130px; }
  .addon { padding: 16px 18px; display: grid; gap: 8px; align-content: start; }
  .addon.on { box-shadow: inset 3px 0 0 var(--accent); }
  .at { display: flex; justify-content: space-between; gap: 10px; }
  h3 { margin: 0; font-size: 1rem; color: var(--text); font-weight: 700; }
  .meta { font-size: 0.8rem; color: var(--text-3); }
  p { margin: 0; font-size: 0.9rem; color: var(--text-2); line-height: 1.45; }
  .req { display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 8px; border-radius: var(--r-xs); font-size: 0.76rem; font-weight: 600; color: var(--text-2); background: var(--control); white-space: nowrap; }
  .flags { display: flex; gap: 6px; flex-wrap: wrap; }
  .flag { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: var(--r-xs); font-size: 0.78rem; color: var(--text-2); background: var(--bg-raised); }
  .flag.up { color: var(--link); }
  .flag.bad { color: var(--err-text); }
  .applybar { position: sticky; bottom: 12px; display: flex; align-items: center; gap: 12px; padding: 10px 12px 10px 16px; font-size: 0.92rem; color: var(--text-2); background: var(--surface-2); }
  .applybar b { color: var(--text); }
  .applybar > span:nth-child(2) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .grow { flex: 1; }
</style>
