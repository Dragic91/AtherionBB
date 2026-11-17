<script lang="ts">
  import { t, tk, tn } from "$lib/i18n";
  // Add-ons = signed manifest components (§2.10): per client profile, add-on profiles, update all,
  // dependency resolution, conflict/outdated warnings. Below them the player's own add-ons
  // (Interface\AddOns): catalog by family with search, on/off per character in WTF AddOns.txt (WTF
  // backed up first, only while the game is closed), delete to the Recycle Bin, and share codes.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { AddonCatalog, AddonCode, AddonEntry, AddonImportPlan, AddonOn, AddonProfile, AddonUpdateInfo, Component } from "$lib/engine";
  import { bytes } from "$lib/format";
  import { onMount } from "svelte";
  import { fly } from "svelte/transition";
  import Icon from "$lib/components/Icon.svelte";
  import Modal from "$lib/components/Modal.svelte";
  import Segmented from "$lib/components/Segmented.svelte";
  import Switch from "$lib/components/Switch.svelte";

  let comps = $state<Component[] | null>(null);
  let updates = $state<AddonUpdateInfo[]>([]);
  let profiles = $state<AddonProfile[]>([]);
  let want = $state<Set<string>>(new Set());
  let cat = $state("All");
  let applying = $state(false);
  let newProfile = $state("");

  // the player's own add-ons ("?addons=mine" opens that tab: deep links, screenshots)
  let tab = $state<"release" | "mine">(typeof location !== "undefined" && new URLSearchParams(location.search).get("addons") === "mine" ? "mine" : "release");
  let mine = $state<AddonCatalog | null>(null);
  let query = $state("");
  let target = $state(""); // "" = all characters, else "ACCOUNT/Realm/Name"
  let pending = $state<Map<string, boolean>>(new Map()); // lowercase folder → wanted on/off
  let saving = $state(false);
  let delAsk = $state<AddonEntry | null>(null);
  let exportOpen = $state(false);
  let exportName = $state("");
  let importText = $state("");
  let importOpen = $state(false);

  async function load() {
    const p = app.settings?.activeProfile ?? "pristine";
    [comps, updates, profiles] = await Promise.all([engine.componentsGet(p), engine.addonUpdatesGet(), engine.addonProfilesGet()]);
    want = new Set(comps.filter((c) => c.enabled).map((c) => c.id));
    await loadMine();
  }
  async function loadMine() {
    try {
      mine = await engine.addonsCatalog();
    } catch (e) {
      mine = { interface: 30300, gameRunning: false, addons: [], characters: [] };
      app.toast("warn", errText(e));
    }
    if (target && !mine.characters.some((c) => c.key === target)) target = "";
    pending = new Map();
  }
  onMount(load);

  const cats = $derived(["All", ...new Set((comps ?? []).map((c) => c.category))]);
  const shown = $derived((comps ?? []).filter((c) => cat === "All" || c.category === cat));
  const changes = $derived((comps ?? []).filter((c) => c.enabled !== want.has(c.id)));
  const userFolders = $derived(new Set((mine?.addons ?? []).filter((a) => !a.managed).map((a) => a.folder.toLowerCase())));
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

  // ---- own add-ons
  const errText = (e: unknown) => {
    const x = e as { code?: string; message?: string };
    return tk(`addons.err.${x?.code ?? ""}`, x?.message ?? String(e));
  };
  const running = $derived(app.engine?.play === "GameRunning" || !!mine?.gameRunning);
  const chars = $derived(mine?.characters ?? []);
  const multiAccount = $derived(new Set(chars.map((c) => c.account)).size > 1);
  const tgt = $derived(target || null);
  const targetLabel = $derived.by(() => {
    const c = chars.find((x) => x.key === target);
    return c ? c.name : t("addons.allChars");
  });
  const groups = $derived(engine.groupAddons(mine?.addons ?? [], query));
  const stateOf = (a: AddonEntry): AddonOn => engine.addonState(a, chars, tgt);
  const wantOf = (a: AddonEntry): AddonOn => pending.get(a.folder.toLowerCase()) ?? stateOf(a);
  const pendingList = $derived([...pending.entries()].map(([k, on]) => ({ a: (mine?.addons ?? []).find((x) => x.folder.toLowerCase() === k)!, on })).filter((x) => x.a));

  function setMine(a: AddonEntry, on: boolean) {
    const m = new Map(pending);
    const put = (x: AddonEntry, v: boolean) => (stateOf(x) === v ? m.delete(x.folder.toLowerCase()) : m.set(x.folder.toLowerCase(), v));
    if (on) {
      const deps = engine.withDeps(a.folder, mine?.addons ?? []).slice(1);
      const pulled = deps.map((f) => (mine?.addons ?? []).find((x) => x.folder === f)!).filter((x) => wantOf(x) !== true);
      pulled.forEach((x) => put(x, true));
      if (pulled.length) app.toast("info", t("addons.depsOn", { list: pulled.map((x) => x.title).join(", ") }));
    } else {
      const users = engine.dependentsOn(a.folder, mine?.addons ?? [], wantOf);
      if (users.length) app.toast("warn", t("addons.needsOff", { name: a.title, list: users.map((x) => x.title).join(", ") }));
    }
    put(a, on);
    pending = m;
  }
  async function saveMine() {
    saving = true;
    try {
      await engine.addonsEnable(tgt, pendingList.map((x) => ({ folder: x.a.folder, enabled: x.on })));
      app.toast("success", t("addons.saved", { target: targetLabel }));
      await loadMine();
    } catch (e) {
      app.toast("warn", errText(e));
    }
    saving = false;
  }
  async function confirmDelete() {
    const a = delAsk;
    if (!a) return;
    delAsk = null;
    try {
      const r = await engine.addonsDelete(a.folder);
      app.toast("success", r.recycled ? t("addons.deletedBin", { name: a.title }) : t("addons.deletedAside", { name: a.title, path: r.movedTo ?? "" }));
      await loadMine();
    } catch (e) {
      app.toast("warn", errText(e));
    }
  }

  // ---- share codes
  const enabledComps = $derived((comps ?? []).filter((c) => c.enabled && !c.core).map((c) => c.id));
  const exportCode = $derived(mine ? engine.exportAddonCode(mine, tgt, enabledComps, exportName) : "");
  const exported = $derived.by(() => {
    const d = engine.decodeAddonCode(exportCode);
    return d.ok ? { a: d.value.addons.length, c: Object.keys(d.value.components).length } : { a: 0, c: 0 };
  });
  async function copyCode() {
    try {
      await navigator.clipboard.writeText(exportCode);
      app.toast("success", t("addons.copied"));
    } catch {
      document.querySelector<HTMLTextAreaElement>("#addon-export-code")?.select();
    }
  }
  const decoded = $derived(engine.decodeAddonCode(importText));
  const importCode = $derived<AddonCode | null>(decoded.ok ? decoded.value : null);
  const plan = $derived<AddonImportPlan | null>(
    importCode && mine ? engine.addonImportPlan(importCode, mine, tgt, (comps ?? []).map((c) => c.id), (comps ?? []).filter((c) => c.enabled).map((c) => c.id)) : null,
  );
  const planEmpty = $derived(!!plan && !plan.enable.length && !plan.disable.length && !plan.componentsOn.length);
  const title = (f: string) => (mine?.addons ?? []).find((a) => a.folder.toLowerCase() === f.toLowerCase())?.title ?? f;
  const compTitle = (id: string) => (comps ?? []).find((c) => c.id === id)?.title ?? id;
  async function applyImport() {
    if (!plan || !importCode) return;
    saving = true;
    try {
      const ch = engine.planChanges(plan, importCode);
      if (ch.length) await engine.addonsEnable(tgt, ch);
      if (plan.componentsOn.length) comps = await engine.componentsSet([...new Set([...(comps ?? []).filter((c) => c.enabled).map((c) => c.id), ...plan.componentsOn])]);
      app.toast("success", t("addons.imported", { target: targetLabel }));
      importOpen = false;
      importText = "";
      await load();
    } catch (e) {
      app.toast("warn", errText(e));
    }
    saving = false;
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

  <Segmented label={t("page.addons")} value={tab} options={[{ value: "release", label: t("addons.fromFeed") }, { value: "mine", label: mine ? `${t("addons.yours")} (${mine.addons.filter((a) => !a.managed).length})` : t("addons.yours") }]} onchange={(v) => (tab = v)} />

  {#if tab === "release"}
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

  {:else}
  <section class="panel pad mine" aria-labelledby="yah">
    <div class="mhead">
      <h2 class="h-section" id="yah">{t("addons.yours")}</h2>
      <span class="dim small">{t("addons.mineHint")}</span>
    </div>
    <div class="mtools">
      <div class="search">
        <Icon name="search" size={15} />
        <label class="sr-only" for="addon-search">{t("addons.search")}</label>
        <input id="addon-search" class="input" type="search" placeholder={t("addons.search")} bind:value={query} />
      </div>
      <label class="dim small" for="addon-char">{t("addons.for")}</label>
      <select id="addon-char" class="input sel" bind:value={target} onchange={() => (pending = new Map())}>
        <option value="">{t("addons.allChars")}</option>
        {#each chars as c (c.key)}<option value={c.key}>{t("addons.charOption", { name: c.name, realm: c.realm })}{multiAccount ? ` (${c.account})` : ""}</option>{/each}
      </select>
      <span class="grow"></span>
      <form class="imp" onsubmit={(e) => { e.preventDefault(); importOpen = true; }}>
        <label class="sr-only" for="addon-import-code">{t("addons.importCode")}</label>
        <input id="addon-import-code" class="input mono" placeholder={t("addons.importCode")} bind:value={importText} autocomplete="off" spellcheck="false" />
        <button class="btn" disabled={!importText.trim()}>{t("addons.preview")}</button>
      </form>
      <button class="btn" data-testid="addon-export" disabled={!mine} onclick={() => (exportOpen = true)}><Icon name="send" size={15} />{t("addons.share")}</button>
    </div>
    {#if running}<div class="note warn" role="status"><Icon name="alert" size={15} />{t("addons.closeGame")}</div>{/if}
    {#if mine && !chars.length}<div class="note" role="status"><Icon name="info" size={15} />{t("addons.noChars")}</div>{/if}

    {#if !mine}
      {#each Array(4) as _}<div class="skel row-skel"></div>{/each}
    {:else if !mine.addons.length}
      <p class="dim empty">{t("addons.empty")}</p>
    {:else if !groups.length}
      <p class="dim empty">{t("addons.noMatch", { q: query })}</p>
    {/if}
    <div class="ulist">
      {#each groups as g (g.key)}
        <div class="group" class:fam={g.family}>
          {#if g.family}<div class="famh"><Icon name="puzzle" size={13} /><b>{g.key}</b><span>{tn("addons.count", g.addons.length)}</span></div>{/if}
          {#each g.addons as a (a.folder)}
            {@const st = wantOf(a)}
            <div class="urow" class:off={st === false} class:dirty={pending.has(a.folder.toLowerCase())}>
              <Switch hideLabel label={t("addons.enable", { name: a.title })} checked={st === true} disabled={running || !chars.length || !a.hasToc} onchange={(v) => setMine(a, v)} />
              <div class="ubody">
                <div class="uline">
                  <b>{a.title}</b>
                  {#if a.title !== a.folder}<span class="mono dim fold">{a.folder}</span>{/if}
                  <span class="meta">{[a.version && `v${a.version}`, a.author && t("addons.by", { author: a.author })].filter(Boolean).join(" · ")}</span>
                </div>
                {#if a.notes}<p>{a.notes}</p>{/if}
                <div class="flags">
                  {#if st === "mixed"}<span class="flag">{t("addons.mixed")}</span>{/if}
                  {#if a.managed}<span class="flag up"><Icon name="shield" size={12} />{t("addons.fromFeed")}</span>{/if}
                  {#if !a.hasToc}<span class="flag bad"><Icon name="alert" size={12} />{t("addons.noToc")}</span>
                  {:else if a.interface === null}<span class="flag warn"><Icon name="clock" size={12} />{t("addons.noInterface")}</span>
                  {:else if a.outdated}<span class="flag warn"><Icon name="clock" size={12} />{t("addons.outdated", { v: a.interface })}</span>
                  {:else if a.tooNew}<span class="flag warn"><Icon name="clock" size={12} />{t("addons.tooNew", { v: a.interface })}</span>{/if}
                  {#if a.missingDeps.length}<span class="flag bad"><Icon name="xCircle" size={12} />{t("addons.missing", { list: a.missingDeps.join(", ") })}</span>{/if}
                  {#if a.deps.length && !a.missingDeps.length}<span class="flag"><Icon name="puzzle" size={12} />{t("addons.needs")} {a.deps.join(", ")}</span>{/if}
                  {#if a.loadOnDemand}<span class="flag">{t("addons.lod")}</span>{/if}
                </div>
              </div>
              {#if !a.managed}
                <button class="icon-btn" aria-label={t("addons.deleteLabel", { name: a.title })} data-testid={`addon-del-${a.folder}`} disabled={running} onclick={() => (delAsk = a)}><Icon name="trash" size={16} /></button>
              {/if}
            </div>
          {/each}
        </div>
      {/each}
    </div>
  </section>
  {/if}

  {#if changes.length || pendingList.length}
    <div class="bars">
      {#if changes.length}
        <div class="applybar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label={t("addons.pending")}>
          <Icon name="puzzle" size={18} />
          <span><b>{tn("addons.changes", changes.length)}</b> · {changes.map((c) => `${want.has(c.id) ? "+" : "−"} ${c.title}`).join(", ")}</span>
          <span class="grow"></span>
          <button class="btn ghost" onclick={() => (want = new Set((comps ?? []).filter((c) => c.enabled).map((c) => c.id)))}>{t("addons.discard")}</button>
          <button class="btn gold" disabled={applying || app.engine?.play === "GameRunning"} onclick={apply}>{applying ? t("play.applying") : t("addons.apply")}</button>
        </div>
      {/if}
      {#if pendingList.length}
        <div class="applybar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label={t("addons.pending")}>
          <Icon name="user" size={18} />
          <span><b>{tn("addons.userChanges", pendingList.length, { target: targetLabel })}</b> · {pendingList.map((x) => `${x.on ? "+" : "−"} ${x.a.title}`).join(", ")}</span>
          <span class="grow"></span>
          <button class="btn ghost" onclick={() => (pending = new Map())}>{t("addons.discard")}</button>
          <button class="btn gold" disabled={saving || running} onclick={saveMine}>{saving ? t("play.applying") : t("addons.apply")}</button>
        </div>
      {/if}
    </div>
  {/if}
</div>

{#if delAsk}
  <Modal title={t("addons.deleteTitle", { name: delAsk.title })} tone="danger" onclose={() => (delAsk = null)}>
    <p>{t("addons.deleteBody", { folder: `Interface\\AddOns\\${delAsk.folder}` })}</p>
    {#if delAsk.dependents.length}
      <div class="note warn"><Icon name="alert" size={15} />{t("addons.deleteDeps", { list: delAsk.dependents.map(title).join(", ") })}</div>
    {/if}
    {#snippet actions()}
      <button class="btn ghost" data-autofocus onclick={() => (delAsk = null)}>{t("common.cancel")}</button>
      <button class="btn danger" disabled={running} onclick={confirmDelete}><Icon name="trash" size={15} />{t("addons.deleteConfirm")}</button>
    {/snippet}
  </Modal>
{/if}

{#if exportOpen}
  <Modal title={t("addons.exportTitle")} eyebrow={t("addons.exportFor", { target: targetLabel })} onclose={() => (exportOpen = false)} width={560}>
    <div class="dlg">
      <label class="fld"><span class="dim small">{t("addons.exportName")}</span><input class="input" maxlength="40" bind:value={exportName} /></label>
      <label class="sr-only" for="addon-export-code">{t("addons.share")}</label>
      <textarea id="addon-export-code" class="input mono code" readonly rows="4" onfocus={(e) => e.currentTarget.select()}>{exportCode}</textarea>
      <span class="dim small">{t("addons.exportCount", { a: exported.a, c: exported.c })}</span>
      <p class="dim small">{t("addons.exportHint")}</p>
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={() => (exportOpen = false)}>{t("common.closeDialog")}</button>
      <button class="btn gold" data-autofocus onclick={copyCode}><Icon name="copy" size={15} />{t("addons.copy")}</button>
    {/snippet}
  </Modal>
{/if}

{#if importOpen}
  <Modal title={importCode?.name ? `${t("addons.importTitle")}: ${importCode.name}` : t("addons.importTitle")} eyebrow={t("addons.importFor", { target: targetLabel })} onclose={() => (importOpen = false)} width={600}>
    <div class="dlg">
      <label class="sr-only" for="addon-import-text">{t("addons.importCode")}</label>
      <textarea id="addon-import-text" class="input mono code" rows="3" bind:value={importText} spellcheck="false"></textarea>
      {#if !decoded.ok}
        <div class="note bad" role="alert"><Icon name="xCircle" size={15} />{tk(`addons.codeErr.${decoded.error}`, decoded.error)}</div>
      {:else if plan}
        {#if planEmpty}<div class="note" role="status"><Icon name="check" size={15} />{t("addons.planNothing")}</div>{/if}
        {#if plan.enable.length}<div class="pl"><b class="ok">+ {t("addons.planOn")}</b><span>{plan.enable.map(title).join(", ")}</span></div>{/if}
        {#if plan.disable.length}<div class="pl"><b class="neg">− {t("addons.planOff")}</b><span>{plan.disable.map(title).join(", ")}</span></div>{/if}
        {#if plan.componentsOn.length}<div class="pl"><b class="ok"><Icon name="download" size={13} /> {t("addons.planComps")}</b><span>{plan.componentsOn.map(compTitle).join(", ")}</span></div>{/if}
        {#if plan.missing.length}<div class="note warn"><Icon name="alert" size={15} /><span><b>{t("addons.planMissing")}:</b> {plan.missing.join(", ")}</span></div>{/if}
        {#if plan.componentsMissing.length}<div class="note warn"><Icon name="alert" size={15} /><span><b>{t("addons.planCompsMissing")}:</b> {plan.componentsMissing.join(", ")}</span></div>{/if}
        {#if plan.unchanged}<span class="dim small">{tn("addons.planUnchanged", plan.unchanged)}</span>{/if}
        {#if running}<div class="note warn"><Icon name="alert" size={15} />{t("addons.closeGame")}</div>{/if}
      {/if}
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={() => (importOpen = false)}>{t("common.cancel")}</button>
      <button class="btn gold" disabled={!plan || planEmpty || saving || running || !chars.length} onclick={applyImport}>{t("addons.importApply")}</button>
    {/snippet}
  </Modal>
{/if}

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
  .flag.warn { color: var(--warn); }
  .bars { position: sticky; bottom: 12px; display: grid; gap: 8px; }
  .applybar { display: flex; align-items: center; gap: 12px; padding: 10px 12px 10px 16px; font-size: 0.92rem; color: var(--text-2); background: var(--surface-2); }
  .applybar b { color: var(--text); }
  .applybar > span:nth-child(2) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .grow { flex: 1; }

  .mine { display: grid; gap: 12px; }
  .mhead { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
  .mtools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .search { position: relative; display: flex; align-items: center; color: var(--text-3); }
  .search :global(svg) { position: absolute; left: 10px; pointer-events: none; }
  .search .input { width: 220px; padding-left: 32px; }
  .sel { width: auto; min-width: 180px; }
  .imp { display: flex; gap: 6px; }
  .imp .input { width: 200px; }
  .note { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: var(--r-xs); background: var(--bg-raised); color: var(--text-2); font-size: 0.88rem; }
  .note.warn { color: var(--warn); }
  .note.bad { color: var(--err-text); }
  .empty { margin: 4px 0; }
  .row-skel { height: 54px; }
  .ulist { display: grid; gap: 8px; }
  .group { display: grid; border-radius: var(--r-xs); background: var(--bg-raised); }
  .group.fam { border: 1px solid var(--line); }
  .famh { display: flex; align-items: center; gap: 8px; padding: 8px 14px 4px; color: var(--text-3); font-size: 0.8rem; }
  .famh b { color: var(--text); font-family: var(--f-head); font-size: 0.92rem; }
  .urow { display: flex; align-items: flex-start; gap: 12px; padding: 10px 14px; }
  .group.fam .urow { padding-left: 24px; }
  .group.fam .urow + .urow { border-top: 1px solid var(--line); }
  .urow.off .ubody { opacity: 0.62; }
  .urow.dirty { box-shadow: inset 3px 0 0 var(--accent); }
  .ubody { flex: 1; min-width: 0; display: grid; gap: 4px; }
  .uline { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .uline b { color: var(--text); font-size: 0.95rem; }
  .fold { font-size: 0.78rem; }
  .ubody p { font-size: 0.86rem; }
  .dlg { display: grid; gap: 10px; }
  .fld { display: grid; gap: 4px; }
  .code { width: 100%; resize: vertical; min-height: 72px; word-break: break-all; font-size: 0.82rem; height: auto; padding: 8px 10px; }
  .pl { display: grid; gap: 2px; font-size: 0.9rem; }
  .pl .ok { color: var(--ok); }
  .pl .neg { color: var(--err-text); }
</style>
