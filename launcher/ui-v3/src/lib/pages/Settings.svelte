<script lang="ts">
  // Every settings.json key (LAUNCHER.md §2.8) + the QoL keys, grouped, validated before save.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { EXTRA_ARGS_ALLOWED, type FullSettings, type WtfBackup } from "$lib/engine";
  import { ago, bytes } from "$lib/format";
  import { onMount } from "svelte";
  import { fly } from "svelte/transition";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";
  import Segmented from "$lib/components/Segmented.svelte";
  import Switch from "$lib/components/Switch.svelte";

  const groups: { id: string; label: string; icon: IconName }[] = [
    { id: "general", label: "General", icon: "gear" },
    { id: "game", label: "Game & launch", icon: "play" },
    { id: "updates", label: "Updates & downloads", icon: "download" },
    { id: "backup", label: "Settings backup", icon: "restore" },
    { id: "network", label: "Network & feed", icon: "network" },
    { id: "appearance", label: "Appearance & access", icon: "eye" },
    { id: "account", label: "Sign-in", icon: "lock" },
    { id: "advanced", label: "Advanced", icon: "cpu" },
  ];
  let group = $state("general");
  let draft = $state<FullSettings>(structuredClone($state.snapshot(app.settings!)) as FullSettings);
  // what the page started from: Save writes only what was edited here, never an old copy of another key
  let base = structuredClone($state.snapshot(app.settings!)) as FullSettings;
  let backups = $state<WtfBackup[]>([]);
  let saving = $state(false);
  onMount(() => void engine.wtfBackupsGet().then((b) => (backups = b)));

  const dirty = $derived(JSON.stringify(draft) !== JSON.stringify(app.settings));
  const errors = $derived.by(() => {
    const e: Record<string, string> = {};
    // the shell also accepts http:// on this PC, the LAN and Tailscale (owner feed), and "" (no feed yet)
    if (draft.feedUrl && !/^https?:\/\/[^\s/]+/.test(draft.feedUrl)) e.feedUrl = "Must be an https:// address (http:// only on this PC, your LAN or Tailscale).";
    if (draft.feedCaPin && !/^[0-9a-f]{64}$/i.test(draft.feedCaPin)) e.feedCaPin = "64 hex characters (SHA-256) or empty.";
    if (draft.realmEndpointOverride && !/^[A-Za-z0-9.-]{1,253}$/.test(draft.realmEndpointOverride)) e.realmEndpointOverride = "Host name or IP only — letters, digits, dots and dashes.";
    if (!(draft.checkIntervalMinutes >= 15 && draft.checkIntervalMinutes <= 1440)) e.checkIntervalMinutes = "Between 15 and 1440 minutes.";
    if (!(draft.maxParallelDownloads >= 1 && draft.maxParallelDownloads <= 8)) e.maxParallelDownloads = "Between 1 and 8.";
    if (draft.bandwidthLimitKbps !== 0 && draft.bandwidthLimitKbps < 256) e.bandwidthLimitKbps = "0 (unlimited) or at least 256 KB/s.";
    if (draft.limitWhilePlayingKbps !== 0 && draft.limitWhilePlayingKbps < 256) e.limitWhilePlayingKbps = "0 (no limit) or at least 256 KB/s.";
    if (draft.lastAccountName.length > 32) e.lastAccountName = "At most 32 characters.";
    if (!/^\d{2}:\d{2}$/.test(draft.updateSchedule.from) || !/^\d{2}:\d{2}$/.test(draft.updateSchedule.to)) e.updateSchedule = "Use HH:MM.";
    if (draft.resolution && !/^\d{3,5}x\d{3,5}$/.test(draft.resolution)) e.resolution = "Like 1920x1080, or empty to keep the game's own setting.";
    for (const [p, v] of Object.entries(draft.profiles)) {
      if (v && !/^[A-Za-z]:\\/.test(v.path)) e[`profile-${p}`] = "Absolute path on a local drive, e.g. D:\\Games\\Atherion";
      if (v && v.path.length >= 120) e[`profile-${p}`] = "Shorter than 120 characters.";
    }
    if (!/^[A-Za-z]:\\/.test(draft.libraryRoot)) e.libraryRoot = "Absolute path on a local drive.";
    return e;
  });
  const errCount = $derived(Object.keys(errors).length);
  const groupErr = (g: string) =>
    ({
      network: ["feedUrl", "feedCaPin", "realmEndpointOverride"],
      updates: ["checkIntervalMinutes", "maxParallelDownloads", "bandwidthLimitKbps", "limitWhilePlayingKbps", "updateSchedule"],
      game: ["resolution", "profile-pristine", "profile-hd"],
      account: ["lastAccountName"],
      advanced: ["libraryRoot"],
    })[g]?.some((k) => errors[k]) ?? false;

  async function save() {
    if (errCount) return;
    saving = true;
    const next = $state.snapshot(draft) as FullSettings;
    try {
      await app.saveSettings(next, base);
      base = structuredClone(next);
    } catch (err) {
      app.dialog = { kind: "error", error: err as import("$lib/engine").CommandError };
    } finally {
      saving = false;
    }
  }
  function toggleArg(a: string) {
    draft.extraLaunchArgs = draft.extraLaunchArgs.includes(a) ? draft.extraLaunchArgs.filter((x) => x !== a) : [...draft.extraLaunchArgs, a];
  }
</script>

{#snippet row(label: string, hint: string | undefined, control: import("svelte").Snippet, err?: string, forId?: string)}
  <div class="row" class:has-err={!!err}>
    <div class="rl">
      {#if forId}<label for={forId}>{label}</label>{:else}<span class="lbl">{label}</span>{/if}
      {#if hint}<span class="hint">{hint}</span>{/if}
    </div>
    <div class="rc">
      {@render control()}
      {#if err}<span class="error-text" role="alert">{err}</span>{/if}
    </div>
  </div>
{/snippet}

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Launcher</div>
      <h1 class="h-display">Settings</h1>
      <p>Saved on this PC only (<span class="mono" title={`${app.boot?.configDir}\\settings.json`}>settings.json</span>). Tokens and passwords are never stored there.</p>
    </div>
  </header>

  <div class="layout">
    <nav class="snav panel" aria-label="Settings sections">
      {#each groups as g}
        <button class:on={group === g.id} aria-current={group === g.id} onclick={() => (group = g.id)}>
          <Icon name={g.icon} size={16} />{g.label}{#if groupErr(g.id)}<span class="edot" aria-label="has errors"></span>{/if}
        </button>
      {/each}
    </nav>

    <section class="form panel" aria-label={groups.find((g) => g.id === group)?.label}>
      {#if group === "general"}
        <h2 class="h-section">General</h2>
        {#snippet c1()}<select id="lang" class="input" bind:value={draft.language}><option value="en">English</option></select>{/snippet}
        {@render row("Language", "More languages with 1.3", c1, undefined, "lang")}
        {#snippet c2()}<Segmented label="Start page" value={draft.startPage} options={[{ value: "home", label: "Home" }, { value: "news", label: "News" }, { value: "addons", label: "Add-ons" }]} onchange={(v) => (draft.startPage = v)} />{/snippet}
        {@render row("Start page", "What opens when the launcher starts", c2)}
        {#snippet c3()}<select id="lb" class="input" bind:value={draft.launchBehavior}><option value="minimize">Minimize</option><option value="tray">Send to tray</option><option value="keep-open">Keep open</option><option value="close">Close the launcher</option></select>{/snippet}
        {@render row("When the game starts", "We recommend Minimize so crashes can be reported", c3, undefined, "lb")}
        {#snippet c3b()}<select id="cb" class="input" bind:value={draft.closeBehavior}><option value="ask">Ask me</option><option value="tray">Send to tray</option><option value="minimize">Minimize</option><option value="close">Quit</option></select>{/snippet}
        {@render row("Window close button", undefined, c3b, undefined, "cb")}
        <div class="sw-list">
          <Switch bind:checked={draft.autoLaunchAfterUpdate} label="Play after updating" hint="Pressing Play on an outdated client updates first, then starts the game" />
          <Switch bind:checked={draft.returnToLauncherOnExit} label="Return to the launcher when the game closes" />
          <Switch bind:checked={draft.startWithWindows} label="Start with Windows" hint="Runs quietly in the tray so updates download ahead of time" />
          <Switch bind:checked={draft.startMinimized} disabled={!draft.startWithWindows} label="Start minimized to tray" />
          <Switch bind:checked={draft.notifyOnRelease} label="Notify me about new releases and maintenance" />
          <Switch bind:checked={draft.sound} label="Interface sounds" />
        </div>
      {:else if group === "game"}
        <h2 class="h-section">Game & launch</h2>
        {#snippet g1()}<Segmented label="Active profile" value={draft.activeProfile} options={[{ value: "pristine", label: "Standard" }, { value: "hd", label: "Ultra-HD" }]} onchange={(v) => (draft.activeProfile = v)} />{/snippet}
        {@render row("Active profile", "Remembered between launches", g1)}
        {#each ["pristine", "hd"] as const as p}
          {#if draft.profiles[p]}
            {#snippet gp()}<div class="pathrow"><input id={`pp-${p}`} class="input mono" bind:value={draft.profiles[p]!.path} aria-invalid={!!errors[`profile-${p}`]} /><button class="btn" onclick={() => (app.wizardOpen = true)}><Icon name="folder" size={15} />Move…</button></div>{/snippet}
            {@render row(`${p === "hd" ? "Ultra-HD" : "Standard"} folder`, undefined, gp, errors[`profile-${p}`], `pp-${p}`)}
          {/if}
        {/each}
        {#snippet g2()}<Segmented label="Window mode" value={draft.windowMode} options={[{ value: "default", label: "As set in game" }, { value: "fullscreen", label: "Fullscreen" }, { value: "windowed", label: "Windowed" }, { value: "borderless", label: "Borderless" }]} onchange={(v) => (draft.windowMode = v)} />{/snippet}
        {@render row("Window mode", undefined, g2)}
        {#snippet g3()}<input id="res" class="input short" bind:value={draft.resolution} aria-invalid={!!errors.resolution} list="reslist" /><datalist id="reslist"><option value="1920x1080"></option><option value="2560x1440"></option><option value="3440x1440"></option><option value="3840x2160"></option></datalist>{/snippet}
        {@render row("Resolution", "Written to Config.wtf on Play; empty keeps the game's own setting", g3, errors.resolution, "res")}
        {#snippet g4()}<div class="args">{#each EXTRA_ARGS_ALLOWED as a}<button class="chip mono" aria-pressed={draft.extraLaunchArgs.includes(a)} onclick={() => toggleArg(a)}>{a}</button>{/each}</div>{/snippet}
        {@render row("Extra launch options", "Only safe, known options are allowed", g4)}
        <div class="sw-list">
          <Switch bind:checked={draft.ascensionHdPatches} label="HD patches" hint="Off starts the client with -hd 0" />
          <Switch bind:checked={draft.clearCacheOnLaunch} label="Clear WDB cache on every launch" hint="The cache is also cleared once automatically when a release changes server data" />
          <Switch bind:checked={draft.graphicsCompatibility} label="Graphics compatibility mode" hint="Disables DXVK (d3d9.dll). Try this if the game will not start, or crashes at login with the Discord or AMD overlay on" />
          <Switch bind:checked={draft.disableGraphicsEnhancements} label="Disable graphics enhancements" hint="Disables dxgi.dll (ReShade and similar)" />
          <Switch bind:checked={draft.fixConfigRealmlist} label="Fix realmlist in Config.wtf" hint="Removes a stale SET realmList line that would point elsewhere" />
          <Switch bind:checked={draft.prefillAccountName} label="Fill in my account name in the game" hint="Writes SET accountName — never the password" />
          <Switch bind:checked={draft.autoLogin} label="Log in automatically" hint="Play signs the game in with a one-time ticket from your launcher sign-in — no password is stored or shown" />
          <Switch bind:checked={draft.autoEnterWorld} disabled={!draft.autoLogin} label="Enter the last character" hint="After an automatic login, go straight into the world with the character you played last" />
        </div>
      {:else if group === "updates"}
        <h2 class="h-section">Updates & downloads</h2>
        {#snippet u1()}<Segmented label="Channel" value={draft.channel} options={[{ value: "stable", label: "Live" }, { value: "test", label: "PTR (test)" }]} onchange={(v) => (draft.channel = v)} />{/snippet}
        {@render row("Release channel", "PTR gets new releases first; the launcher follows the same channel", u1)}
        {#snippet u2()}<div class="pinrow">{#if draft.pinnedVersion}<span class="chip active"><Icon name="lock" size={13} />{draft.pinnedVersion}</span><button class="btn sm" onclick={() => (draft.pinnedVersion = null)}>Unpin</button>{:else}<span class="dim">Not pinned — always latest</span><button class="btn sm ghost" onclick={() => app.go("patchnotes")}>Version history</button>{/if}</div>{/snippet}
        {@render row("Pinned version", "Roll back to and stay on one release", u2)}
        <div class="sw-list">
          <Switch bind:checked={draft.autoCheckUpdates} label="Check for updates automatically" />
          <Switch bind:checked={draft.backgroundDownloads} label="Download updates in the background" hint="Ready to play the moment you open the launcher" />
        </div>
        {#snippet u3()}<input id="ci" class="input short num" type="number" min="15" max="1440" bind:value={draft.checkIntervalMinutes} aria-invalid={!!errors.checkIntervalMinutes} /><span class="unit">minutes</span>{/snippet}
        {@render row("Check every", undefined, u3, errors.checkIntervalMinutes, "ci")}
        {#snippet u4()}<input id="par" type="range" min="1" max="8" bind:value={draft.maxParallelDownloads} class="range" /><span class="unit num">{draft.maxParallelDownloads}</span>{/snippet}
        {@render row("Parallel downloads", "More is faster on fast networks", u4, errors.maxParallelDownloads, "par")}
        {#snippet u5()}<input id="bw" class="input short num" type="number" min="0" step="256" bind:value={draft.bandwidthLimitKbps} aria-invalid={!!errors.bandwidthLimitKbps} /><span class="unit">KB/s · 0 = unlimited</span>{/snippet}
        {@render row("Bandwidth limit", undefined, u5, errors.bandwidthLimitKbps, "bw")}
        {#snippet u6()}<input id="bwp" class="input short num" type="number" min="0" step="256" bind:value={draft.limitWhilePlayingKbps} aria-invalid={!!errors.limitWhilePlayingKbps} /><span class="unit">KB/s while playing</span>{/snippet}
        {@render row("Limit while playing", "Keeps your game smooth during background downloads", u6, errors.limitWhilePlayingKbps, "bwp")}
        {#snippet u7()}<div class="sched"><Switch bind:checked={draft.updateSchedule.enabled} label="Only download between" /><input aria-label="From" class="input time" type="time" bind:value={draft.updateSchedule.from} disabled={!draft.updateSchedule.enabled} /><span class="unit">and</span><input aria-label="To" class="input time" type="time" bind:value={draft.updateSchedule.to} disabled={!draft.updateSchedule.enabled} /></div>{/snippet}
        {@render row("Update schedule", "e.g. overnight", u7, errors.updateSchedule)}
        <div class="sw-list">
          <Switch bind:checked={draft.allowHardLinks} label="Share files between profiles (hard links)" hint="Standard and Ultra-HD share every unchanged file: a tool that edits a file in one profile changes it in the other too (Repair restores it). Your original client folder is never linked, always copied." />
          <Switch bind:checked={draft.autoUpdateLauncher} label="Update the launcher automatically" hint={engine.connected.launcherUpdate ? undefined : `Not connected yet. ${engine.NOT_CONNECTED_TEXT.launcherUpdate}`} disabled={!engine.connected.launcherUpdate} />
          <Switch bind:checked={draft.autoUpdateAddons} label="Update add-ons automatically" hint="Not connected yet: add-on updates arrive with the add-on feed." disabled />
        </div>
      {:else if group === "backup"}
        <h2 class="h-section">Settings backup</h2>
        <p class="lead">Your keybinds, macros, UI layouts and SavedVariables (the <span class="mono">WTF</span> folder), backed up to a local archive.</p>
        <form class="bk-new" onsubmit={async (e) => { e.preventDefault(); const b = await app.attempt(() => engine.wtfBackupCreate("")); if (b) { backups = b; app.toast("success", "Backup created"); } }}>
          <span class="dim">Archives are named after the profile and the time.</span>
          <button class="btn gold"><Icon name="plus" size={15} />Back up now</button>
        </form>
        <ul class="bk">
          {#each backups as b (b.id)}
            <li>
              <Icon name="restore" size={18} />
              <span class="bt"><b>{b.label}</b><span class="dim">{ago(b.createdAt, app.now)}{b.files ? ` · ${b.files} files` : ""} · {bytes(b.sizeBytes)} · {b.profile === "hd" ? "Ultra-HD" : "Standard"}</span></span>
              <button class="btn sm" onclick={async () => { try { await engine.wtfRestore(b.id); app.toast("success", `Restored “${b.label}”`); } catch (err) { app.toast("warn", (err as { message: string }).message); } }}>Restore</button>
            </li>
          {/each}
        </ul>
        <div class="sw-list">
          <Switch bind:checked={draft.syncWtfBetweenPcs} label="Sync settings between my PCs" hint={engine.connected.wtfSync ? "Through your private feed only — never a public cloud" : `Not connected yet. ${engine.NOT_CONNECTED_TEXT.wtfSync}`} disabled={!engine.connected.wtfSync} />
        </div>
      {:else if group === "network"}
        <h2 class="h-section">Network & feed</h2>
        {#snippet n1()}<input id="fu" class="input mono" bind:value={draft.feedUrl} aria-invalid={!!errors.feedUrl} />{/snippet}
        {@render row("Feed address", "From your installer", n1, errors.feedUrl, "fu")}
        {#snippet n2()}<input id="ca" class="input mono" placeholder="(none — public certificate)" bind:value={draft.feedCaPin} aria-invalid={!!errors.feedCaPin} />{/snippet}
        {@render row("Pinned CA (SHA-256)", "Only for a LAN feed with its own certificate", n2, errors.feedCaPin, "ca")}
        {#snippet n3()}<input id="ro" class="input mono" placeholder="(automatic: LAN, then Tailscale)" bind:value={draft.realmEndpointOverride} aria-invalid={!!errors.realmEndpointOverride} />{/snippet}
        {@render row("Realm address override", "Leave empty to pick the first endpoint that answers", n3, errors.realmEndpointOverride, "ro")}
        <div class="sw-list"><Switch bind:checked={draft.feedAutoDetect} label="Find the feed automatically on LAN and Tailscale" hint="Not connected yet: enter the feed address from your installer above." disabled /></div>
      {:else if group === "appearance"}
        <h2 class="h-section">Appearance & accessibility</h2>
        {#snippet a1()}<Segmented label="Theme" value={draft.theme} options={[{ value: "dark", label: "Forge (dark)" }, { value: "light", label: "Snowlight" }, { value: "system", label: "System" }]} onchange={(v) => (draft.theme = v)} />{/snippet}
        {@render row("Theme", undefined, a1)}
        {#snippet a2()}<Segmented label="Reduced motion" value={draft.reducedMotion} options={[{ value: "system", label: "Follow Windows" }, { value: "on", label: "Reduce" }, { value: "off", label: "Full" }]} onchange={(v) => (draft.reducedMotion = v)} />{/snippet}
        {@render row("Motion", "Reduce turns embers, fog and parallax off", a2)}
        {#snippet a3()}<input id="us" type="range" min="0.8" max="1.5" step="0.05" bind:value={draft.uiScale} class="range" /><span class="unit num">{Math.round(draft.uiScale * 100)}%</span>{/snippet}
        {@render row("Interface scale", "On top of Windows display scaling", a3, undefined, "us")}
        {#snippet a4()}<input id="fs" type="range" min="0.9" max="1.3" step="0.05" bind:value={draft.fontScale} class="range" /><span class="unit num">{Math.round(draft.fontScale * 100)}%</span>{/snippet}
        {@render row("Text size", undefined, a4, undefined, "fs")}
        <div class="kbd panel">
          <b>Keyboard</b>
          <span><kbd>Tab</kbd> move · <kbd>Enter</kbd> activate · <kbd>Esc</kbd> close · <kbd>Ctrl</kbd>+<kbd>1</kbd>…<kbd>9</kbd> pages · <kbd>←</kbd><kbd>→</kbd> switch options</span>
        </div>
      {:else if group === "account"}
        <h2 class="h-section">Sign-in</h2>
        <div class="sw-list"><Switch bind:checked={draft.rememberLogin} label="Keep me signed in" hint="Pre-ticks “Keep me logged in” on the sign-in screen. The session is stored with Windows DPAPI; the password itself is never saved" /></div>
        {#snippet s1()}<input id="lan" class="input" maxlength="40" bind:value={draft.lastAccountName} aria-invalid={!!errors.lastAccountName} />{/snippet}
        {@render row("Prefilled account name", undefined, s1, errors.lastAccountName, "lan")}
      {:else}
        <h2 class="h-section">Advanced</h2>
        {#snippet v1()}<select id="ll" class="input" bind:value={draft.logLevel}><option value="info">Info</option><option value="debug">Debug</option><option value="trace">Trace</option></select>{/snippet}
        {@render row("Log level", "Debug only when asked by support; applies after a restart", v1, undefined, "ll")}
        {#snippet v2()}<input id="lr" class="input mono" bind:value={draft.libraryRoot} aria-invalid={!!errors.libraryRoot} />{/snippet}
        {@render row("Library folder", "Parent folder for new profiles", v2, errors.libraryRoot, "lr")}
        {#snippet v3()}<span class="dim">{draft.dismissedNotices.length} hidden</span><button class="btn sm" disabled={!draft.dismissedNotices.length} onclick={() => (draft.dismissedNotices = [])}>Show again</button>{/snippet}
        {@render row("Dismissed notices", undefined, v3)}
        {#snippet v4()}<span class="mono dim">{draft.window.w}×{draft.window.h}{draft.window.maximized ? " · maximized" : ""} · schema v{draft.schemaVersion}</span>{/snippet}
        {@render row("Window", "Restored on start", v4)}
        <div class="tray">
          <div class="tray-l"><b>Tray menu</b><span class="dim">Right-click the Atherion icon next to the clock</span></div>
          <ul class="tray-menu" aria-label="Tray menu preview">
            {#each engine.trayMenu as item, i}
              <li class:sep={i === 3 || i === 5}>{item}</li>
            {/each}
          </ul>
        </div>
        <div class="danger-zone">
          <div><b>Uninstall a profile</b><span class="dim">Removes the launcher’s files; asks before touching your settings, screenshots or add-ons.</span></div>
          <button class="btn danger" onclick={() => (app.dialog = { kind: "uninstall" })}><Icon name="trash" size={15} />Uninstall…</button>
        </div>
      {/if}
    </section>
  </div>

  {#if dirty}
    <div class="savebar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label="Unsaved changes">
      {#if errCount}<Icon name="alert" size={17} /><span class="err">{errCount} field{errCount > 1 ? "s need" : " needs"} attention</span>{:else}<Icon name="info" size={17} /><span>You have unsaved changes</span>{/if}
      <span class="grow"></span>
      <button class="btn ghost" onclick={() => (draft = structuredClone($state.snapshot(app.settings!)) as FullSettings)}>Revert</button>
      <button class="btn gold" disabled={!!errCount || saving} onclick={save}>{saving ? "Saving…" : "Save changes"}</button>
    </div>
  {/if}
</div>

<style>
  /* Battle.net settings layout: category list left (selected row highlighted), form right, bottom action bar */
  .layout { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 16px; align-items: start; }
  .snav { padding: 8px 0; display: grid; position: sticky; top: 0; }
  .snav button { display: flex; align-items: center; gap: 12px; height: 40px; padding: 0 16px; border: 0; background: none; color: var(--text-2); font-size: 0.95rem; text-align: left; }
  .snav button :global(svg) { color: var(--text-3); }
  .snav button:hover { color: var(--text); background: rgba(255, 255, 255, 0.04); }
  .snav button.on { color: var(--text); background: var(--control); box-shadow: inset 3px 0 0 var(--accent); }
  .snav button.on :global(svg) { color: var(--text); }
  .edot { margin-left: auto; width: 7px; height: 7px; border-radius: 50%; background: var(--err); }
  .form { padding: 22px 26px 26px; display: grid; gap: 2px; align-content: start; }
  .form > .h-section { margin-bottom: 8px; font-size: 1.2rem; text-transform: none; font-weight: 700; }
  .lead { margin: 0 0 12px; color: var(--text-2); font-size: 0.94rem; }
  .row { display: grid; grid-template-columns: minmax(180px, 0.9fr) minmax(0, 1.4fr); gap: 18px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--line); }
  .rl { display: grid; gap: 2px; }
  .rl label, .lbl { font-size: 0.95rem; color: var(--text); }
  .rc { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; min-width: 0; }
  .rc > .input { flex: 1; min-width: 0; }
  .rc :global(.input) { background: var(--bg-raised); }
  .rc > :global(.seg) { min-width: 0; max-width: 100%; background: var(--bg-raised); }
  .rc > :global(.seg button) { flex: none; }
  .rc .error-text { flex-basis: 100%; }
  .input.short { width: 110px; flex: none !important; }
  .input.time { width: 110px; }
  .unit { font-size: 0.86rem; color: var(--text-3); }
  .range { flex: 1; accent-color: var(--primary); max-width: 260px; }
  .pathrow { display: flex; gap: 8px; flex: 1; min-width: 0; }
  .pathrow .input { flex: 1; min-width: 0; }
  .pathrow .btn { --h: 36px; }
  .args { display: flex; gap: 6px; flex-wrap: wrap; }
  .pinrow { display: flex; align-items: center; gap: 10px; }
  .sched { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .sw-list { display: grid; gap: 16px; padding: 16px 0 8px; }
  .bk-new { display: flex; gap: 8px; }
  .bk { list-style: none; margin: 12px 0 4px; padding: 0; display: grid; gap: 4px; }
  .bk li { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: var(--r-xs); background: var(--bg-raised); }
  .bk li :global(svg) { color: var(--text-2); }
  .bt { flex: 1; display: grid; font-size: 0.82rem; color: var(--text-3); }
  .bt b { font-size: 0.95rem; color: var(--text); font-weight: 600; }
  .kbd { margin-top: 16px; padding: 12px 14px; display: grid; gap: 4px; font-size: 0.88rem; color: var(--text-2); background: var(--bg-raised); }
  .kbd b { color: var(--text); }
  kbd { display: inline-block; padding: 0 6px; border-radius: var(--r-xs); background: var(--control); font-family: var(--f-mono); font-size: 0.78rem; color: var(--text); }
  .tray { display: flex; gap: 24px; align-items: flex-start; padding: 16px 0; border-bottom: 1px solid var(--line); }
  .tray-l { display: grid; gap: 2px; flex: 1; font-size: 0.88rem; color: var(--text-2); }
  .tray-l b { font-size: 0.95rem; color: var(--text); font-weight: 600; }
  /* the native Windows tray menu's own colours (preview of a system menu, not the palette) */
  .tray-menu { list-style: none; margin: 0; padding: 4px; width: 230px; border-radius: var(--r-s); background: #202227; border: 1px solid #3a3d42; box-shadow: var(--shadow-2); font-family: "Segoe UI", var(--f-ui); font-size: 0.86rem; color: #eee; }
  .tray-menu li { padding: 6px 12px; border-radius: var(--r-xs); }
  .tray-menu li:first-child { font-weight: 700; }
  .tray-menu li.sep { border-top: 1px solid #3a3d42; margin-top: 4px; padding-top: 8px; }
  .danger-zone { display: flex; align-items: center; gap: 16px; margin-top: 16px; padding: 14px 16px; border-radius: var(--r-s); background: var(--bg-raised); box-shadow: inset 3px 0 0 var(--err); }
  .danger-zone div { flex: 1; display: grid; gap: 2px; font-size: 0.88rem; color: var(--text-2); }
  .danger-zone b { color: var(--text); font-size: 0.95rem; }
  .savebar { position: sticky; bottom: 12px; display: flex; align-items: center; gap: 12px; padding: 10px 12px 10px 16px; font-size: 0.94rem; color: var(--text-2); background: var(--surface-2); }
  .savebar :global(svg) { color: var(--accent); }
  .err { color: var(--err-text); }
  .grow { flex: 1; }
  @container page (max-width: 820px) { .layout { grid-template-columns: 180px minmax(0, 1fr); } .row { grid-template-columns: 1fr; gap: 8px; } .tray { flex-direction: column; } }
</style>
