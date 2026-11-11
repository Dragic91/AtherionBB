<script lang="ts">
  // First-run wizard (LAUNCHER.md §2.2): language → feed → client source → folder → profiles → plan.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { FolderProbe, InstallPlan, ProfileId, SourceMode } from "$lib/engine";
  import { bytes, duration } from "$lib/format";
  import { onMount } from "svelte";
  import { fade, fly } from "svelte/transition";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";

  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  const STEPS = ["Language", "Update feed", "Client source", "Folder", "Profiles", "Review"] as const;
  let step = $state(Math.min(5, Math.max(0, Number(q.get("wizard") ?? 1) - 1 || 0)));
  let lang = $state("en");
  let feedUrl = $state(app.settings?.feedUrl ?? "");
  let token = $state("");
  let feedState = $state<"idle" | "checking" | "ok" | "fail">("idle");
  let detected = $state<{ path: string; version: string; sizeBytes: number }[] | null>(null);
  let mode = $state<SourceMode>("adopt");
  let path = $state("E:\\Bronzebeard\\game\\client");
  let target = $state("D:\\Games\\Bronzebeard\\Standard");
  let probe = $state<FolderProbe | null>(null);
  let probing = $state(false);
  let profiles = $state<ProfileId[]>(["pristine"]);
  let plan = $state<InstallPlan | null>(null);

  onMount(() => {
    void engine.wizardDetectClients().then((d) => (detected = d));
    if (step >= 3) void check();
    if (step >= 5) void makePlan();
    if (step >= 1) feedState = "ok";
  });

  async function testFeed() {
    feedState = "checking";
    await new Promise((r) => setTimeout(r, 900));
    feedState = /^https:\/\//.test(feedUrl) ? "ok" : "fail";
  }
  async function check() {
    probing = true;
    probe = await engine.wizardProbeFolder(mode === "in-place" ? path : target, mode);
    probing = false;
  }
  async function makePlan() {
    plan = await engine.wizardPlan(mode, profiles);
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
    await engine.profileCreate(mode, target, profiles);
    app.wizardOpen = false;
    app.toast("success", "Profile created — starting the download");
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
    <Logo width={230} animate={false} />
    <ol class="steps">
      {#each STEPS as s, i}
        <li class:done={i < step} class:now={i === step} aria-current={i === step ? "step" : undefined}>
          <span class="n">{#if i < step}<Icon name="check" size={13} stroke={2.6} />{:else}{i + 1}{/if}</span>{s}
        </li>
      {/each}
    </ol>
    <p class="note dim">Your existing client folder is opened read-only. Nothing is written to it unless you choose “Manage in place”.</p>
  </aside>

  <section class="main panel strong">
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
          <p class="muted">Pre-filled from your installer. The launcher found the feed on your network automatically.</p>
          <div class="grid2">
            <div class="field"><label for="furl">Feed address</label><input id="furl" class="input" bind:value={feedUrl} /></div>
            <div class="field"><label for="ftok">Device token <span class="dim">(or sign in later)</span></label><input id="ftok" class="input" type="password" placeholder="bbfeed_…" bind:value={token} /></div>
          </div>
          <div class="detect">
            <span class="chip active"><Icon name="network" size={14} />LAN · 192.168.1.40</span>
            <span class="chip"><Icon name="cloud" size={14} />Tailscale · bb.tailnet.ts.net</span>
            <button class="btn sm" onclick={testFeed}>{feedState === "checking" ? "Checking…" : "Test connection"}</button>
          </div>
          {#if feedState === "ok"}<p class="ok-line"><Icon name="shield" size={15} />Signature valid · release 1.2.0 on stable · key bb-feed-2026a</p>{/if}
          {#if feedState === "fail"}<p class="error-text">The address must start with https:// (error BB-FEED-DNS).</p>{/if}
        {:else if step === 2}
          <h2 id="wzh">Where does the game come from?</h2>
          <div class="opts three">
            <button class="opt" role="radio" aria-checked={mode === "adopt"} onclick={() => (mode = "adopt")}>
              <Icon name="copy" size={22} /><b>Adopt an existing client</b><span>Recommended. Reuses your files by hard link — only the changes are downloaded. Your folder is never modified.</span>
            </button>
            <button class="opt" role="radio" aria-checked={mode === "in-place"} onclick={() => (mode = "in-place")}>
              <Icon name="folder" size={22} /><b>Manage in place</b><span>The chosen folder becomes the profile. Your WTF, add-ons and screenshots are kept.</span>
            </button>
            <button class="opt" role="radio" aria-checked={mode === "full"} onclick={() => (mode = "full")}>
              <Icon name="download" size={22} /><b>Full install</b><span>Empty folder, everything comes from the private feed (about 43 GB).</span>
            </button>
          </div>
          {#if mode !== "full"}
            <div class="pk-l">Clients found on this PC</div>
            {#if detected}
              {#each detected as d}
                <button class="found" aria-pressed={path === d.path} onclick={() => (path = d.path)}>
                  <Icon name="mountain" size={18} /><span class="ft"><b class="mono">{d.path}</b><span>{d.version} · {bytes(d.sizeBytes)}</span></span>
                  {#if path === d.path}<Icon name="check" size={16} />{/if}
                </button>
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
          {#if probe?.ok}<p class="ok-line"><Icon name="disk" size={15} />{bytes(probe.freeBytes)} free · {probe.hardLinks ? "hard links supported: adoption costs no extra space" : "no hard links: files will be copied"}</p>{/if}
        {:else if step === 4}
          <h2 id="wzh">Pick your profiles</h2>
          <p class="muted">Each profile is its own folder with its own settings. The second shares every common file with the first.</p>
          <div class="opts">
            <button class="opt prof" role="checkbox" aria-checked={profiles.includes("pristine")} onclick={() => toggleProfile("pristine")}>
              <span class="pimg graded"><img src="/img/valley-sm.webp" alt="" /></span><b>Standard</b><span>The release as made for the realm. Fast on any PC.</span>
            </button>
            <button class="opt prof" role="checkbox" aria-checked={profiles.includes("hd")} onclick={() => toggleProfile("hd")}>
              <span class="pimg graded"><img src="/img/aurora-sm.webp" alt="" /></span><b>Ultra-HD</b><span>Upscaled textures, HD models, DXVK, optional ReShade. +9.8 GB.</span>
            </button>
          </div>
        {:else}
          <h2 id="wzh">Ready to forge</h2>
          {#if plan}
            <div class="plan">
              <div><span class="big num">{plan.filesFromSource.toLocaleString("en-US")}</span><span>files from your client</span></div>
              <div><span class="big num">{plan.filesToDownload.toLocaleString("en-US")}</span><span>files to download</span></div>
              <div><span class="big num">{bytes(plan.downloadBytes)}</span><span>download</span></div>
              <div><span class="big num">~{duration(plan.etaSec)}</span><span>estimated time</span></div>
            </div>
            <p class="ok-line"><Icon name="disk" size={15} />{bytes(plan.freeBytes)} free on the target drive — enough room.</p>
          {:else}
            <div class="skel h110"></div>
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
  .wz { position: fixed; inset: 0; z-index: 90; display: grid; grid-template-columns: 300px 1fr; gap: 24px; padding: 40px 48px; background: radial-gradient(circle at 30% 30%, rgba(30, 18, 8, 0.75), rgba(0, 0, 0, 0.9)); backdrop-filter: blur(8px); }
  .side { display: grid; align-content: start; gap: 22px; }
  .steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; }
  .steps li { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: 8px; color: var(--text-3); font-weight: 600; font-size: 0.9rem; }
  .n { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; border: 1px solid var(--line-strong); font-size: 0.78rem; font-family: var(--f-display); font-weight: 800; }
  .steps .done { color: var(--text-2); }
  .steps .done .n { background: var(--gold-600); color: var(--gold-50); border-color: var(--gold-400); }
  .steps .now { color: var(--gold-50); background: rgba(255, 220, 160, 0.07); }
  .steps .now .n { background: var(--metal-gold); color: #2a1606; border-color: #f7d690; box-shadow: 0 0 14px rgba(255, 160, 70, 0.5); }
  .note { font-size: 0.78rem; line-height: 1.5; }
  .main { position: relative; display: flex; flex-direction: column; padding: 32px 36px 22px; min-height: 0; }
  .x { position: absolute; top: 14px; right: 14px; }
  .content { flex: 1; overflow-y: auto; display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: 14px; padding-right: 6px; }
  h2 { margin: 0; font-family: var(--f-display); font-size: 1.8rem; font-weight: 700; color: var(--gold-50); }
  .opts { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .opts.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .opt { display: grid; align-content: start; gap: 6px; padding: 16px; border-radius: 12px; border: 1px solid var(--line); background: rgba(255, 230, 180, 0.03); color: var(--text-2); text-align: left; font-size: 0.8rem; line-height: 1.45; }
  .opt :global(svg) { color: var(--gold-300); }
  .opt b { color: var(--text); font-size: 0.98rem; }
  .opt:hover:not(:disabled) { border-color: var(--line-strong); }
  .opt:disabled { opacity: 0.45; cursor: not-allowed; }
  .opt[aria-checked="true"] { border-color: var(--gold-300); background: linear-gradient(180deg, rgba(228, 178, 99, 0.15), rgba(228, 178, 99, 0.03)); box-shadow: inset 0 0 0 1px var(--gold-400), 0 0 26px -10px rgba(255, 160, 70, 0.6); }
  .prof { padding: 0 0 14px; overflow: hidden; }
  .prof b, .prof > span:last-child { padding: 0 14px; }
  .pimg { display: block; height: 110px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  .detect { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .ok-line { display: flex; align-items: center; gap: 8px; color: #bfe8c6; font-size: 0.86rem; margin: 0; }
  .pk-l { font-size: 0.64rem; font-weight: 750; letter-spacing: 0.18em; text-transform: uppercase; color: var(--text-3); margin-top: 6px; }
  .found { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--line); background: rgba(0, 0, 0, 0.3); color: var(--text-2); text-align: left; }
  .found[aria-pressed="true"] { border-color: var(--gold-300); color: var(--gold-100); }
  .ft { flex: 1; display: grid; font-size: 0.76rem; color: var(--text-3); min-width: 0; }
  .ft b { color: var(--text); font-weight: 400; overflow: hidden; text-overflow: ellipsis; }
  .pathrow { display: flex; gap: 8px; }
  .checks { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
  .checks li { display: flex; align-items: center; gap: 8px; font-size: 0.86rem; color: var(--text); }
  .checks li :global(svg) { color: var(--ok); flex: none; }
  .checks li.bad { color: #ffc2b5; }
  .checks li.bad :global(svg) { color: var(--err); }
  .plan { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
  .plan div { display: grid; gap: 2px; padding: 16px; border-radius: 12px; border: 1px solid var(--line); background: rgba(0, 0, 0, 0.3); font-size: 0.78rem; color: var(--text-3); }
  .big { font-family: var(--f-display); font-size: 1.5rem; font-weight: 700; color: var(--gold-50); }
  footer { display: flex; justify-content: space-between; padding-top: 16px; border-top: 1px solid var(--line); margin-top: 12px; }
  @media (max-width: 1180px) {
    .wz { grid-template-columns: 240px 1fr; padding: 24px 28px; }
    .side :global(svg.logo) { width: 200px; height: auto; }
    .plan { grid-template-columns: 1fr 1fr; }
  }
</style>
