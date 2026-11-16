<script lang="ts">
  // First-run wizard (LAUNCHER.md §2.2): language → feed → client source → folder → profiles → plan.
  import { art, artFallback } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { FolderProbe, InstallPlan, ProfileId, SourceMode } from "$lib/engine";
  import { bytes, duration } from "$lib/format";
  import { onMount } from "svelte";
  import { fade, fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";

  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  const STEPS = ["Language", "Update feed", "Game source", "Folder", "Profiles", "Review"] as const;
  let step = $state(Math.min(5, Math.max(0, Number(q.get("wizard") ?? 1) - 1 || 0)));
  let lang = $state("en");
  let feedUrl = $state(app.settings?.feedUrl ?? "");
  let token = $state("");
  let feedState = $state<"idle" | "checking" | "ok" | "fail">("idle");
  let detected = $state<{ path: string; version: string; sizeBytes: number }[] | null>(null);
  let mode = $state<SourceMode>("adopt");
  // source client (adopt / in-place) and new profile folder, pre-filled from the engine
  let path = $state("");
  let target = $state("");
  let feedMsg = $state("");
  let probe = $state<FolderProbe | null>(null);
  let probing = $state(false);
  let profiles = $state<ProfileId[]>(["pristine"]);
  let plan = $state<InstallPlan | null>(null);
  let planError = $state("");

  onMount(() => {
    void engine.wizardDetectClients().then((d) => {
      detected = d;
      if (!path && d.length) path = d[0].path;
      // nothing to copy from on this PC: the launcher downloads the whole game
      if (!d.length && mode === "adopt") mode = "full";
    });
    void engine.wizardSuggestions().then((s) => {
      if (!target) target = s.suggested.pristine;
      if (step >= 3) void check();
      if (step >= 5) void makePlan();
    });
    if (step >= 2) feedState = "ok";
  });

  async function testFeed() {
    feedState = "checking";
    try {
      const t = await engine.feedConnect(feedUrl.trim(), token);
      token = "";
      feedState = t.ok ? "ok" : "fail";
      const where = t.channel === "test" ? "PTR" : "Live";
      feedMsg = t.ok
        ? `Signature valid · release ${t.version} on ${where}${t.offline ? " (cached copy, feed unreachable)" : ""}${t.tokenStored ? " · device token stored (DPAPI)" : ""}`
        : `${t.error?.message ?? "The feed did not answer."}${t.error?.code ? ` (${t.error.code})` : ""}`;
    } catch (e) {
      feedState = "fail";
      feedMsg = (e as { message?: string }).message ?? String(e);
    }
  }
  async function check() {
    probing = true;
    try {
      probe = await engine.wizardProbeFolder(mode === "in-place" ? path : target, mode);
    } finally {
      probing = false;
    }
  }
  async function makePlan() {
    plan = null;
    planError = "";
    try {
      plan = await engine.wizardPlan(mode, profiles, mode === "in-place" ? path : target, path);
    } catch (e) {
      planError = (e as { message?: string }).message ?? String(e);
    }
  }
  function next() {
    if (step === 3) void makePlan();
    step = Math.min(STEPS.length - 1, step + 1);
    if (step === 3) void check();
    if (step === 5) void makePlan();
  }
  const canNext = $derived(
    step === 1 ? feedState === "ok" : step === 3 ? !!probe?.ok && !probing : step === 4 ? profiles.length > 0 : true,
  );
  async function install() {
    try {
      await engine.profileCreate(mode, mode === "in-place" ? path : target, profiles, path);
    } catch (e) {
      planError = (e as { message?: string }).message ?? String(e);
      return;
    }
    app.wizardOpen = false;
    app.toast("success", "Profile created — starting the install");
    await engine.engineUpdate();
  }
  function toggleProfile(p: ProfileId) {
    profiles = profiles.includes(p) ? profiles.filter((x) => x !== p) : [...profiles, p];
  }
  function key(e: KeyboardEvent) {
    if (e.key === "Escape") app.wizardOpen = false;
  }
</script>

<svelte:window onkeydown={key} />

<div class="wz" role="dialog" aria-modal="true" aria-labelledby="wzh" transition:fade={{ duration: 200 }}>
  <aside class="side">
    <Logo variant="lockup" size={20} />
    <ol class="steps">
      {#each STEPS as s, i}
        <li class:done={i < step} class:now={i === step} aria-current={i === step ? "step" : undefined}>
          <span class="n">{#if i < step}<Icon name="check" size={13} stroke={2.6} />{:else}{i + 1}{/if}</span>{s}
        </li>
      {/each}
    </ol>
    <p class="note dim">A game folder you already have is only read. Nothing is written to it unless you choose “Manage in place”.</p>
  </aside>

  <section class="main">
    <button class="icon-btn x" aria-label="Close setup" onclick={() => (app.wizardOpen = false)}><Icon name="close" /></button>
    {#key step}
      <div class="content" in:fly={{ x: 24, duration: 300 }}>
        <div class="eyebrow">Step {step + 1} of {STEPS.length}</div>
        {#if step === 0}
          <h2 id="wzh">Choose your language</h2>
          <p class="muted">Text in the launcher. More languages arrive with later releases.</p>
          <div class="opts">
            {#each [["en", "English", "Default"], ["de", "Deutsch", "Coming with 1.3"], ["fr", "Français", "Coming with 1.3"]] as [v, l, h]}
              <button class="opt" role="radio" aria-checked={lang === v} disabled={v !== "en"} onclick={() => (lang = v)}><b>{l}</b><span>{h}</span></button>
            {/each}
          </div>
        {:else if step === 1}
          <h2 id="wzh">Connect to the update feed</h2>
          <p class="muted">Pre-filled from your installer. Paste the device token you were given; it is stored with Windows DPAPI, never in settings.</p>
          <div class="grid2">
            <div class="field"><label for="furl">Feed address</label><input id="furl" class="input" bind:value={feedUrl} /></div>
            <div class="field"><label for="ftok">Device token <span class="dim">(or sign in later)</span></label><input id="ftok" class="input" type="password" placeholder="bbfeed_…" bind:value={token} /></div>
          </div>
          <div class="detect">
            <button class="btn sm" onclick={testFeed}>{feedState === "checking" ? "Checking…" : "Test connection"}</button>
          </div>
          {#if feedState === "ok"}<p class="ok-line"><Icon name="shield" size={15} />{feedMsg}</p>{/if}
          {#if feedState === "fail"}<p class="error-text" role="alert">{feedMsg}</p>{/if}
        {:else if step === 2}
          <h2 id="wzh">Where does the game come from?</h2>
          <div class="opts three">
            <button class="opt" role="radio" aria-checked={mode === "adopt"} onclick={() => (mode = "adopt")}>
              <Icon name="copy" size={22} /><b>Copy a game folder you have</b><span>{detected?.length ? "Recommended. " : ""}Copies an Atherion game folder into a new profile (never linked to it), so only the differences are downloaded. That folder is never modified.</span>
            </button>
            <button class="opt" role="radio" aria-checked={mode === "in-place"} onclick={() => (mode = "in-place")}>
              <Icon name="folder" size={22} /><b>Manage in place</b><span>The chosen folder becomes the profile. Your WTF, add-ons and screenshots are kept.</span>
            </button>
            <button class="opt" role="radio" aria-checked={mode === "full"} onclick={() => (mode = "full")}>
              <Icon name="download" size={22} /><b>Download the game</b><span>{detected && !detected.length ? "Recommended. " : ""}The launcher installs the complete game into an empty folder and keeps it updated (about 43 GB).</span>
            </button>
          </div>
          {#if mode !== "full"}
            <div class="pk-l">Game folders found on this PC</div>
            {#if detected}
              {#each detected as d}
                <button class="found" aria-pressed={path === d.path} onclick={() => (path = d.path)}>
                  <Icon name="mountain" size={18} /><span class="ft"><b class="mono">{d.path}</b><span>{d.version}{d.sizeBytes ? ` · ${bytes(d.sizeBytes)}` : ""}</span></span>
                  {#if path === d.path}<Icon name="check" size={16} />{/if}
                </button>
              {:else}
                <p class="dim">None found. Pick the folder on the next step, or choose “Download the game”.</p>
              {/each}
            {:else}
              <div class="skel h52"></div>
            {/if}
          {/if}
        {:else if step === 3}
          <h2 id="wzh">{mode === "in-place" ? "Confirm the game folder" : "Choose the install folder"}</h2>
          <div class="pathrow">
            {#if mode === "in-place"}
              <input class="input mono" aria-label="Game folder" bind:value={path} onchange={check} />
            {:else}
              <input class="input mono" aria-label="Install folder" bind:value={target} onchange={check} />
            {/if}
            <button class="btn" onclick={check}><Icon name="folder" size={15} />Browse…</button>
          </div>
          <ul class="checks" aria-live="polite">
            {#if probing || !probe}
              {#each [0, 1, 2, 3, 4] as _}<li class="skel h22"></li>{/each}
            {:else}
              {#each probe.checks as c}
                <li class:bad={!c.ok}><Icon name={c.ok ? "check" : "xCircle"} size={15} />{c.label}{#if c.detail}<span class="dim"> — {c.detail}</span>{/if}</li>
              {/each}
            {/if}
          </ul>
          {#if probe?.ok}<p class="ok-line"><Icon name="disk" size={15} />{bytes(probe.freeBytes)} free · {probe.hardLinks ? "hard links supported: a second profile shares unchanged files with the first" : "no hard links: every profile is a full copy"}</p>{/if}
        {:else if step === 4}
          <h2 id="wzh">Pick your profiles</h2>
          <p class="muted">Each profile is its own folder with its own settings. The second shares every unchanged file with the first (hard links): editing such a file in one profile changes it in both; Repair restores it.</p>
          <div class="opts">
            <button class="opt prof" role="checkbox" aria-checked={profiles.includes("pristine")} onclick={() => toggleProfile("pristine")}>
              <span class="pimg graded"><img src={art("ls-eastern-kingdoms", true)} use:artFallback alt="" /></span><b>Standard</b><span>The release as made for the realm. Fast on any PC.</span>
            </button>
            <button class="opt prof" role="checkbox" aria-checked={profiles.includes("hd")} onclick={() => toggleProfile("hd")}>
              <span class="pimg graded"><img src={art("ls-molten-core", true)} use:artFallback alt="" /></span><b>Ultra-HD</b><span>Upscaled textures, HD models, DXVK, optional ReShade. +9.8 GB.</span>
            </button>
          </div>
        {:else}
          <h2 id="wzh">Ready to install</h2>
          {#if plan}
            <div class="plan">
              <div><span class="big num">{plan.filesFromSource.toLocaleString("en-US")}</span><span>files you already have</span></div>
              <div><span class="big num">{plan.filesToDownload.toLocaleString("en-US")}</span><span>files to download</span></div>
              <div><span class="big num">{bytes(plan.downloadBytes)}</span><span>download</span></div>
              <div><span class="big num">~{duration(plan.etaSec)}</span><span>estimated time</span></div>
            </div>
            <p class="ok-line"><Icon name="disk" size={15} />{plan.version ? `Release ${plan.version} · ` : ""}{plan.spaceNeeded ? `needs ${bytes(plan.spaceNeeded)} · ` : ""}{bytes(plan.freeBytes)} free on the target drive{plan.copiesFromSource ? " · files are copied from your game folder, never linked to it" : ""}</p>
          {:else if planError}
            <p class="error-text" role="alert">{planError}</p>
          {:else}
            <div class="skel h110"></div>
            <p class="dim">Checking your game folder to see what can be reused — this can take a minute.</p>
          {/if}
        {/if}
      </div>
    {/key}
    <footer>
      <button class="btn ghost" disabled={step === 0} onclick={() => (step = Math.max(0, step - 1))}><Icon name="chevLeft" size={15} />Back</button>
      {#if step < STEPS.length - 1}
        <button class="btn gold" disabled={!canNext} onclick={next}>Continue<Icon name="chevRight" size={15} /></button>
      {:else}
        <button class="btn gold lg" disabled={!plan} onclick={install}><Icon name="download" size={16} />Install</button>
      {/if}
    </footer>
  </section>
</div>

<style>
  /* Battle.net installer look: dark full-window sheet, step list left, content right, blue primary bottom-right */
  .wz { position: fixed; inset: 0; z-index: 90; display: grid; grid-template-columns: 280px 1fr; background: var(--bg); }
  .side { display: grid; align-content: start; gap: 28px; padding: 40px 28px; background: var(--bg-raised); border-right: 1px solid var(--line); }
  .steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
  .steps li { display: flex; align-items: center; gap: 12px; padding: 9px 10px; border-radius: var(--r-xs); color: var(--text-3); font-size: 0.95rem; }
  .n { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; border: 1.5px solid var(--outline); font-size: 0.8rem; font-family: var(--f-head); font-weight: 700; }
  .steps .done { color: var(--text-2); }
  .steps .done .n { background: var(--control-active); border-color: transparent; color: var(--text); }
  .steps .now { color: var(--text); background: var(--surface); }
  .steps .now .n { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
  .note { font-size: 0.84rem; line-height: 1.5; }
  .main { position: relative; display: flex; flex-direction: column; padding: 40px 48px 24px; min-height: 0; }
  .x { position: absolute; top: 26px; right: 20px; }
  .content { flex: 1; overflow-y: auto; display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: 14px; padding-right: 6px; max-width: 880px; }
  h2 { margin: 0; font-size: 1.7rem; font-weight: 700; color: var(--text); }
  .opts { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .opts.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .opt { display: grid; align-content: start; gap: 6px; padding: 16px; border-radius: var(--r-s); border: 1px solid transparent; background: var(--surface); color: var(--text-2); text-align: left; font-size: 0.86rem; line-height: 1.45; }
  .opt :global(svg) { color: var(--text-2); }
  .opt b { color: var(--text); font-size: 1rem; font-family: var(--f-head); }
  .opt:hover:not(:disabled) { background: var(--control); }
  .opt:disabled { opacity: 0.45; cursor: not-allowed; }
  .opt[aria-checked="true"] { border-color: var(--accent); background: var(--accent-tint); }
  .opt[aria-checked="true"] :global(svg) { color: var(--accent); }
  .prof { padding: 0 0 14px; overflow: hidden; }
  .prof b, .prof > span:last-child { padding: 0 14px; }
  .pimg { display: block; height: 110px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  .detect { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .ok-line { display: flex; align-items: center; gap: 8px; color: var(--ok); font-size: 0.92rem; margin: 0; }
  .pk-l { font-family: var(--f-head); font-size: 0.76rem; font-weight: 700; text-transform: uppercase; color: var(--text-3); margin-top: 6px; }
  .found { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: var(--r-s); border: 1px solid transparent; background: var(--surface); color: var(--text-2); text-align: left; }
  .found:hover { background: var(--control); }
  .found[aria-pressed="true"] { border-color: var(--accent); }
  .ft { flex: 1; display: grid; font-size: 0.82rem; color: var(--text-3); min-width: 0; }
  .ft b { color: var(--text); font-weight: 400; overflow: hidden; text-overflow: ellipsis; }
  .pathrow { display: flex; gap: 8px; }
  .checks { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  .checks li { display: flex; align-items: center; gap: 8px; font-size: 0.92rem; color: var(--text); }
  .checks li :global(svg) { color: var(--ok); flex: none; }
  .checks li.bad { color: var(--err-text); }
  .checks li.bad :global(svg) { color: var(--err); }
  .plan { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
  .plan div { display: grid; gap: 2px; padding: 16px; border-radius: var(--r-s); background: var(--surface); font-size: 0.84rem; color: var(--text-3); }
  .big { font-family: var(--f-head); font-size: 1.5rem; font-weight: 700; color: var(--text); }
  footer { display: flex; justify-content: space-between; padding-top: 18px; border-top: 1px solid var(--line); margin-top: 12px; max-width: 880px; }
  footer :global(.btn) { --h: 38px; }
  @media (max-width: 1180px) {
    .wz { grid-template-columns: 230px 1fr; }
    .side { padding: 28px 20px; }
    .main { padding: 28px 28px 20px; }
    .plan { grid-template-columns: 1fr 1fr; }
  }
</style>
