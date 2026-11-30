<script lang="ts">
  import { notConnectedText } from "$lib/i18n/engine-text";
  import { i18n, isLang, LANGS, LANG_NAMES, t, tn } from "$lib/i18n";
  // Every settings.json key (LAUNCHER.md §2.8) + the QoL keys, grouped, validated before save.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { EXTRA_ARGS_ALLOWED, type FullSettings, type WineStatus, type WtfBackup } from "$lib/engine";
  import { ago, bytes } from "$lib/format";
  import { onMount } from "svelte";
  import { fly } from "svelte/transition";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";
  import Segmented from "$lib/components/Segmented.svelte";
  import Switch from "$lib/components/Switch.svelte";

  const groups = $derived<{ id: string; label: string; icon: IconName }[]>([
    { id: "general", label: t("settings.g.general"), icon: "gear" },
    { id: "game", label: t("settings.g.game"), icon: "play" },
    { id: "updates", label: t("settings.g.updates"), icon: "download" },
    { id: "backup", label: t("settings.g.backup"), icon: "restore" },
    { id: "network", label: t("settings.g.network"), icon: "network" },
    { id: "appearance", label: t("settings.g.appearance"), icon: "eye" },
    { id: "account", label: t("settings.g.account"), icon: "lock" },
    { id: "advanced", label: t("settings.g.advanced"), icon: "cpu" },
  ]);
  let group = $state("general");
  let draft = $state<FullSettings>(structuredClone($state.snapshot(app.settings!)) as FullSettings);
  // what the page started from: Save writes only what was edited here, never an old copy of another key
  let base = structuredClone($state.snapshot(app.settings!)) as FullSettings;
  let backups = $state<WtfBackup[]>([]);
  let saving = $state(false);
  onMount(() => void engine.wtfBackupsGet().then((b) => (backups = b)));
  // Linux: the game runs through Wine / Proton (docs/systems/LINUX.md); Windows paths and labels elsewhere
  const linux = $derived(app.boot?.platform === "linux");
  const absPath = (p: string) => (linux ? /^\/[^/]/.test(p) : /^[A-Za-z]:\\/.test(p));
  let wine = $state<WineStatus | null>(null);
  const refreshWine = () =>
    void engine
      .wineStatus()
      .then((w) => (wine = w))
      .catch(() => (wine = null));
  onMount(() => {
    if (linux) refreshWine();
  });
  const runnerLabel = (k: string) => ({ umu: "umu-run (Proton)", wine: "Wine", proton: "Steam Proton", custom: t("settings.linux.custom") })[k] ?? k;
  /** = bb-client wine::valid_command: printable, ≤ 512 characters, quotes closed. */
  const commandOk = (c: string) => {
    if (c.length > 512 || /[\u0000-\u001f\u007f]/.test(c) || !c.trim()) return false;
    let q = "";
    for (const ch of c) {
      if (q) {
        if (ch === q) q = "";
      } else if (ch === '"' || ch === "'") q = ch;
    }
    return !q;
  };
  const prefixOk = (p: string) => !p || (/^\/[^/]/.test(p) && !/(^|\/)\.\.?(\/|$)/.test(p) && p.length <= 1024);

  const dirty = $derived(JSON.stringify(draft) !== JSON.stringify(app.settings));
  const errors = $derived.by(() => {
    const e: Record<string, string> = {};
    // the shell also accepts http:// on this PC, the LAN and Tailscale (owner feed), and "" (no feed yet)
    if (draft.feedUrl && !/^https?:\/\/[^\s/]+/.test(draft.feedUrl)) e.feedUrl = t("settings.err.feedUrl");
    if (draft.feedCaPin && !/^[0-9a-f]{64}$/i.test(draft.feedCaPin)) e.feedCaPin = t("settings.err.caPin");
    if (draft.realmEndpointOverride && !/^[A-Za-z0-9.-]{1,253}$/.test(draft.realmEndpointOverride)) e.realmEndpointOverride = t("settings.err.host");
    if (!(draft.checkIntervalMinutes >= 15 && draft.checkIntervalMinutes <= 1440)) e.checkIntervalMinutes = t("settings.err.interval");
    if (!(draft.maxParallelDownloads >= 1 && draft.maxParallelDownloads <= 8)) e.maxParallelDownloads = t("settings.err.parallel");
    if (draft.bandwidthLimitKbps !== 0 && draft.bandwidthLimitKbps < 256) e.bandwidthLimitKbps = t("settings.err.bandwidth");
    if (draft.limitWhilePlayingKbps !== 0 && draft.limitWhilePlayingKbps < 256) e.limitWhilePlayingKbps = t("settings.err.bandwidthPlay");
    if (draft.lastAccountName.length > 32) e.lastAccountName = t("settings.err.accountName");
    if (!/^\d{2}:\d{2}$/.test(draft.updateSchedule.from) || !/^\d{2}:\d{2}$/.test(draft.updateSchedule.to)) e.updateSchedule = t("settings.err.time");
    if (draft.resolution && !/^\d{3,5}x\d{3,5}$/.test(draft.resolution)) e.resolution = t("settings.err.resolution");
    for (const [p, v] of Object.entries(draft.profiles)) {
      if (v && !absPath(v.path)) e[`profile-${p}`] = t(linux ? "settings.err.pathExampleLinux" : "settings.err.pathExample");
      if (v && v.path.length >= 120) e[`profile-${p}`] = t("settings.err.pathLong");
    }
    if (!absPath(draft.libraryRoot)) e.libraryRoot = t("settings.err.path");
    if (linux && draft.wineRunner === "custom" && !commandOk(draft.wineCommand)) e.wineCommand = t("settings.err.command");
    if (linux && !prefixOk(draft.winePrefix)) e.winePrefix = t("settings.err.prefix");
    return e;
  });
  const errCount = $derived(Object.keys(errors).length);
  const groupErr = (g: string) =>
    ({
      network: ["feedUrl", "feedCaPin", "realmEndpointOverride"],
      updates: ["checkIntervalMinutes", "maxParallelDownloads", "bandwidthLimitKbps", "limitWhilePlayingKbps", "updateSchedule"],
      game: ["resolution", "profile-pristine", "profile-hd", "wineCommand", "winePrefix"],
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
      if (linux) refreshWine();
    } catch (err) {
      app.dialog = { kind: "error", error: err as import("$lib/engine").CommandError };
    } finally {
      saving = false;
    }
  }
  /** Language applies at once and is stored right away (not part of Save / Revert). */
  async function changeLanguage(v: string) {
    if (!isLang(v)) return;
    draft.language = v;
    draft.languageSelected = true;
    base = { ...base, language: v, languageSelected: true };
    await app.setLanguage(v);
  }
  // D-042 game executable per profile: follow the release (default) or force Ascension.exe / Atherion.exe
  const exeLabel = (c: engine.GameExeChoice) =>
    c === "release" ? t("settings.gameExe.release") : c === "Atherion.exe" ? t("settings.gameExe.atherion") : t("settings.gameExe.ascension");
  /** What Play would start with the edited (unsaved) choice: override > the installed release's exe > Ascension.exe. */
  const startsWith = (p: "pristine" | "hd") => engine.effectiveGameExe(draft.profiles[p]?.gameExe, app.engine?.releaseGameExe?.[p]);
  function setGameExe(p: "pristine" | "hd", v: string) {
    const cur = draft.profiles[p];
    if (!cur || !(engine.GAME_EXE_CHOICES as readonly string[]).includes(v)) return;
    draft.profiles[p] = engine.withGameExeChoice(cur, v as engine.GameExeChoice);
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
      <div class="eyebrow">{t("settings.eyebrow")}</div>
      <h1 class="h-display">{t("page.settings")}</h1>
      <p>{t("settings.intro1")} (<span class="mono" title={`${app.boot?.configDir}\\settings.json`}>settings.json</span>). {t("settings.intro2")}</p>
    </div>
  </header>

  <div class="layout">
    <nav class="snav panel" aria-label={t("settings.sections")}>
      {#each groups as g}
        <button class:on={group === g.id} aria-current={group === g.id} onclick={() => (group = g.id)}>
          <Icon name={g.icon} size={16} />{g.label}{#if groupErr(g.id)}<span class="edot" aria-label={t("settings.hasErrors")}></span>{/if}
        </button>
      {/each}
    </nav>

    <section class="form panel" aria-label={groups.find((g) => g.id === group)?.label}>
      {#if group === "general"}
        <h2 class="h-section">{t("settings.g.general")}</h2>
        {#snippet c1()}<select id="lang" class="input" value={i18n.lang} onchange={(e) => void changeLanguage((e.currentTarget as HTMLSelectElement).value)}>{#each LANGS as l}<option value={l} lang={l}>{LANG_NAMES[l]}</option>{/each}</select>{/snippet}
        {@render row(t("settings.language"), t("settings.languageHint"), c1, undefined, "lang")}
        {#snippet c2()}<Segmented label={t("settings.startPage")} value={draft.startPage} options={[{ value: "home", label: t("page.home") }, { value: "news", label: t("page.news") }, { value: "addons", label: t("page.addons") }]} onchange={(v) => (draft.startPage = v)} />{/snippet}
        {@render row(t("settings.startPage"), t("settings.startPageHint"), c2)}
        {#snippet c3()}<select id="lb" class="input" bind:value={draft.launchBehavior}><option value="minimize">{t("behavior.minimize")}</option><option value="tray">{t("behavior.tray")}</option><option value="keep-open">{t("behavior.keepOpen")}</option><option value="close">{t("settings.closeLauncher")}</option></select>{/snippet}
        {@render row(t("settings.whenGameStarts"), t("settings.whenGameStartsHint"), c3, undefined, "lb")}
        {#snippet c3b()}<select id="cb" class="input" bind:value={draft.closeBehavior}><option value="ask">{t("settings.askMe")}</option><option value="tray">{t("behavior.tray")}</option><option value="minimize">{t("behavior.minimize")}</option><option value="close">{t("behavior.quit")}</option></select>{/snippet}
        {@render row(t("settings.closeButton"), undefined, c3b, undefined, "cb")}
        <div class="sw-list">
          <Switch bind:checked={draft.autoLaunchAfterUpdate} label={t("settings.playAfterUpdate")} hint={t("settings.playAfterUpdateHint")} />
          <Switch bind:checked={draft.returnToLauncherOnExit} label={t("settings.returnOnExit")} />
          <Switch bind:checked={draft.startWithWindows} label={t(linux ? "settings.startWithLogin" : "settings.startWithWindows")} hint={t("settings.startWithWindowsHint")} />
          <Switch bind:checked={draft.startMinimized} disabled={!draft.startWithWindows} label={t("settings.startMinimized")} />
          <Switch bind:checked={draft.notifyOnRelease} label={t("settings.notify")} />
          <Switch bind:checked={draft.sound} label={t("settings.sounds")} />
        </div>
      {:else if group === "game"}
        <h2 class="h-section">{t("settings.g.game")}</h2>
        {#snippet g1()}<Segmented label={t("settings.activeProfile")} value={draft.activeProfile} options={[{ value: "pristine", label: t("profile.std") }, { value: "hd", label: t("profile.hd") }]} onchange={(v) => (draft.activeProfile = v)} />{/snippet}
        {@render row(t("settings.activeProfile"), t("settings.activeProfileHint"), g1)}
        {#each ["pristine", "hd"] as const as p}
          {#if draft.profiles[p]}
            {#snippet gp()}<div class="pathrow"><input id={`pp-${p}`} class="input mono" bind:value={draft.profiles[p]!.path} aria-invalid={!!errors[`profile-${p}`]} /><button class="btn" onclick={() => (app.wizardOpen = true)}><Icon name="folder" size={15} />{t("settings.move")}</button></div>{/snippet}
            {@render row(t("settings.profileFolder", { profile: p === "hd" ? t("profile.hd") : t("profile.std") }), undefined, gp, errors[`profile-${p}`], `pp-${p}`)}
            {#snippet ge()}<div class="exerow"><select id={`gexe-${p}`} class="input" value={engine.gameExeChoice(draft.profiles[p])} onchange={(e) => setGameExe(p, (e.currentTarget as HTMLSelectElement).value)}>{#each engine.GAME_EXE_CHOICES as c}<option value={c}>{exeLabel(c)}</option>{/each}</select><span class="exe-starts" data-gexe-starts={p} aria-live="polite"><Icon name="play" size={13} />{t("settings.gameExe.starts", { exe: exeLabel(startsWith(p)) })}</span></div>{/snippet}
            {@render row(t("settings.gameExe", { profile: p === "hd" ? t("profile.hd") : t("profile.std") }), t("settings.gameExeHint"), ge, undefined, `gexe-${p}`)}
          {/if}
        {/each}
        {#snippet g2()}<Segmented label={t("settings.windowMode")} value={draft.windowMode} options={[{ value: "default", label: t("settings.wm.default") }, { value: "fullscreen", label: t("settings.wm.fullscreen") }, { value: "windowed", label: t("settings.wm.windowed") }, { value: "borderless", label: t("settings.wm.borderless") }]} onchange={(v) => (draft.windowMode = v)} />{/snippet}
        {@render row(t("settings.windowMode"), undefined, g2)}
        {#snippet g3()}<input id="res" class="input short" bind:value={draft.resolution} aria-invalid={!!errors.resolution} list="reslist" /><datalist id="reslist"><option value="1920x1080"></option><option value="2560x1440"></option><option value="3440x1440"></option><option value="3840x2160"></option></datalist>{/snippet}
        {@render row(t("settings.resolution"), t("settings.resolutionHint"), g3, errors.resolution, "res")}
        {#snippet g4()}<div class="args">{#each EXTRA_ARGS_ALLOWED as a}<button class="chip mono" aria-pressed={draft.extraLaunchArgs.includes(a)} onclick={() => toggleArg(a)}>{a}</button>{/each}</div>{/snippet}
        {@render row(t("settings.extraArgs"), t("settings.extraArgsHint"), g4)}
        <div class="sw-list">
          <Switch bind:checked={draft.ascensionHdPatches} label={t("play.hdPatches")} hint={t("settings.hdHint")} />
          <Switch bind:checked={draft.clearCacheOnLaunch} label={t("settings.clearCache")} hint={t("settings.clearCacheHint")} />
          <Switch bind:checked={draft.graphicsCompatibility} label={t("settings.gfxCompat")} hint={t("settings.gfxCompatHint")} />
          <Switch bind:checked={draft.disableGraphicsEnhancements} label={t("settings.noGfx")} hint={t("settings.noGfxHint")} />
          <Switch bind:checked={draft.fixConfigRealmlist} label={t("settings.fixRealmlist")} hint={t("settings.fixRealmlistHint")} />
          <Switch bind:checked={draft.prefillAccountName} label={t("settings.prefill")} hint={t("settings.prefillHint")} />
          <Switch bind:checked={draft.autoLogin} label={t("settings.autoLogin")} hint={t("settings.autoLoginHint")} />
          <Switch bind:checked={draft.autoEnterWorld} disabled={!draft.autoLogin} label={t("settings.autoEnter")} hint={t("settings.autoEnterHint")} />
        </div>
        {#if linux}
          <h3 class="h-sub">{t("settings.linux.title")}</h3>
          <p class="lead">{t("settings.linux.lead")}</p>
          {#snippet w1()}<select id="wrun" class="input" bind:value={draft.wineRunner}><option value="auto">{t("settings.linux.auto")}</option><option value="umu">{runnerLabel("umu")}</option><option value="wine">{runnerLabel("wine")}</option><option value="proton">{runnerLabel("proton")}</option><option value="custom">{runnerLabel("custom")}</option></select>{/snippet}
          {@render row(t("settings.linux.runner"), t("settings.linux.runnerHint"), w1, undefined, "wrun")}
          {#if draft.wineRunner === "custom"}
            {#snippet w2()}<input id="wcmd" class="input mono" bind:value={draft.wineCommand} placeholder="gamemoderun wine" aria-invalid={!!errors.wineCommand} />{/snippet}
            {@render row(t("settings.linux.command"), t("settings.linux.commandHint"), w2, errors.wineCommand, "wcmd")}
          {/if}
          {#snippet w3()}<input id="wpfx" class="input mono" bind:value={draft.winePrefix} placeholder={wine?.defaultPrefix ?? ""} aria-invalid={!!errors.winePrefix} />{/snippet}
          {@render row(t("settings.linux.prefix"), t("settings.linux.prefixHint", { path: wine?.defaultPrefix ?? "…" }), w3, errors.winePrefix, "wpfx")}
          <div class="sw-list">
            <Switch bind:checked={draft.wineDxvkHudOff} label={t("settings.linux.dxvkHud")} hint={t("settings.linux.dxvkHudHint")} />
          </div>
          <div class="wine-status" role="status">
            {#if wine?.chosen}
              <span class="chip active"><Icon name="play" size={13} />{t("settings.linux.found", { runner: runnerLabel(wine.chosen.kind) })}</span>
              <span class="mono dim">{wine.chosen.program}</span>
            {:else if wine}
              <span class="error-text">{t("settings.linux.none")}{wine.error ? `: ${wine.error.message}` : ""}</span>
            {/if}
            <button class="btn sm ghost" onclick={refreshWine}>{t("settings.linux.detect")}</button>
          </div>
          {#if wine && wine.detected.length}
            <p class="hint-line dim">{t("settings.linux.detected")}: {wine.detected.map((r) => `${runnerLabel(r.kind)} (${r.program})`).join(", ")}</p>
          {/if}
          {#if dirty}<p class="hint-line dim">{t("settings.linux.savedNote")}</p>{/if}
        {/if}
      {:else if group === "updates"}
        <h2 class="h-section">{t("settings.g.updates")}</h2>
        {#snippet u1()}<Segmented label={t("settings.channel")} value={draft.channel} options={[{ value: "stable", label: "Live" }, { value: "test", label: t("settings.ptr") }]} onchange={(v) => (draft.channel = v)} />{/snippet}
        {@render row(t("settings.releaseChannel"), t("settings.releaseChannelHint"), u1)}
        {#snippet u2()}<div class="pinrow">{#if draft.pinnedVersion}<span class="chip active"><Icon name="lock" size={13} />{draft.pinnedVersion}</span><button class="btn sm" onclick={() => (draft.pinnedVersion = null)}>{t("settings.unpin")}</button>{:else}<span class="dim">{t("settings.notPinned")}</span><button class="btn sm ghost" onclick={() => app.go("patchnotes")}>{t("dlg.versionHistory")}</button>{/if}</div>{/snippet}
        {@render row(t("settings.pinned"), t("settings.pinnedHint"), u2)}
        <div class="sw-list">
          <Switch bind:checked={draft.autoCheckUpdates} label={t("settings.autoCheck")} />
          <Switch bind:checked={draft.backgroundDownloads} label={t("settings.bgDownload")} hint={t("settings.bgDownloadHint")} />
          <Switch bind:checked={draft.autoPredownload} label={t("settings.autoPredl")} hint={t("settings.autoPredlHint")} />
        </div>
        {#snippet u3()}<input id="ci" class="input short num" type="number" min="15" max="1440" bind:value={draft.checkIntervalMinutes} aria-invalid={!!errors.checkIntervalMinutes} /><span class="unit">{t("settings.minutes")}</span>{/snippet}
        {@render row(t("settings.checkEvery"), undefined, u3, errors.checkIntervalMinutes, "ci")}
        {#snippet u4()}<input id="par" type="range" min="1" max="8" bind:value={draft.maxParallelDownloads} class="range" /><span class="unit num">{draft.maxParallelDownloads}</span>{/snippet}
        {@render row(t("settings.parallel"), t("settings.parallelHint"), u4, errors.maxParallelDownloads, "par")}
        {#snippet u5()}<input id="bw" class="input short num" type="number" min="0" step="256" bind:value={draft.bandwidthLimitKbps} aria-invalid={!!errors.bandwidthLimitKbps} /><span class="unit">{t("settings.kbUnlimited")}</span>{/snippet}
        {@render row(t("settings.bandwidth"), undefined, u5, errors.bandwidthLimitKbps, "bw")}
        {#snippet u6()}<input id="bwp" class="input short num" type="number" min="0" step="256" bind:value={draft.limitWhilePlayingKbps} aria-invalid={!!errors.limitWhilePlayingKbps} /><span class="unit">{t("settings.kbPlaying")}</span>{/snippet}
        {@render row(t("settings.limitPlaying"), t("settings.limitPlayingHint"), u6, errors.limitWhilePlayingKbps, "bwp")}
        {#snippet u7()}<div class="sched"><Switch bind:checked={draft.updateSchedule.enabled} label={t("settings.onlyBetween")} /><input aria-label={t("settings.from")} class="input time" type="time" bind:value={draft.updateSchedule.from} disabled={!draft.updateSchedule.enabled} /><span class="unit">{t("settings.and")}</span><input aria-label={t("settings.to")} class="input time" type="time" bind:value={draft.updateSchedule.to} disabled={!draft.updateSchedule.enabled} /></div>{/snippet}
        {@render row(t("settings.schedule"), t("settings.scheduleHint"), u7, errors.updateSchedule)}
        <div class="sw-list">
          <Switch bind:checked={draft.allowHardLinks} label={t("settings.hardLinks")} hint={t("settings.hardLinksHint")} />
          <Switch bind:checked={draft.autoUpdateLauncher} label={t("settings.autoUpdateLauncher")} hint={engine.connected.launcherUpdate ? undefined : `${t("nc.title")} ${notConnectedText("launcherUpdate")}`} disabled={!engine.connected.launcherUpdate} />
          <Switch bind:checked={draft.autoUpdateAddons} label={t("settings.autoUpdateAddons")} hint={t("settings.autoUpdateAddonsHint")} disabled />
        </div>
      {:else if group === "backup"}
        <h2 class="h-section">{t("settings.g.backup")}</h2>
        <p class="lead">{t("settings.backupLead")}</p>
        <form class="bk-new" onsubmit={async (e) => { e.preventDefault(); const b = await app.attempt(() => engine.wtfBackupCreate("")); if (b) { backups = b; app.toast("success", t("settings.backupCreated")); } }}>
          <span class="dim">{t("settings.backupNames")}</span>
          <button class="btn gold"><Icon name="plus" size={15} />{t("settings.backupNow")}</button>
        </form>
        <ul class="bk">
          {#each backups as b (b.id)}
            <li>
              <Icon name="restore" size={18} />
              <span class="bt"><b>{b.label}</b><span class="dim">{ago(b.createdAt, app.now)}{b.files ? ` · ${tn("common.files", b.files)}` : ""} · {bytes(b.sizeBytes)} · {b.profile === "hd" ? t("profile.hd") : t("profile.std")}</span></span>
              <button class="btn sm" onclick={async () => { try { await engine.wtfRestore(b.id); app.toast("success", t("settings.restored", { name: b.label })); } catch (err) { app.toast("warn", (err as { message: string }).message); } }}>{t("settings.restore")}</button>
            </li>
          {/each}
        </ul>
        <div class="sw-list">
          <Switch bind:checked={draft.syncWtfBetweenPcs} label={t("settings.sync")} hint={engine.connected.wtfSync ? t("settings.syncHint") : `${t("nc.title")} ${notConnectedText("wtfSync")}`} disabled={!engine.connected.wtfSync} />
        </div>
      {:else if group === "network"}
        <h2 class="h-section">{t("settings.g.network")}</h2>
        {#snippet n1()}<input id="fu" class="input mono" bind:value={draft.feedUrl} aria-invalid={!!errors.feedUrl} />{/snippet}
        {@render row(t("settings.feedUrl"), t("settings.feedUrlHint"), n1, errors.feedUrl, "fu")}
        {#snippet n2()}<input id="ca" class="input mono" placeholder={t("settings.caPlaceholder")} bind:value={draft.feedCaPin} aria-invalid={!!errors.feedCaPin} />{/snippet}
        {@render row(t("settings.ca"), t("settings.caHint"), n2, errors.feedCaPin, "ca")}
        {#snippet n3()}<input id="ro" class="input mono" placeholder={t("settings.realmPlaceholder")} bind:value={draft.realmEndpointOverride} aria-invalid={!!errors.realmEndpointOverride} />{/snippet}
        {@render row(t("settings.realmOverride"), t("settings.realmOverrideHint"), n3, errors.realmEndpointOverride, "ro")}
        <div class="sw-list"><Switch bind:checked={draft.feedAutoDetect} label={t("settings.autoDetect")} hint={t("settings.autoDetectHint")} disabled /></div>
      {:else if group === "appearance"}
        <h2 class="h-section">{t("settings.appearanceTitle")}</h2>
        {#snippet a1()}<Segmented label={t("settings.theme")} value={draft.theme} options={[{ value: "dark", label: t("settings.themeDark") }, { value: "light", label: t("settings.themeLight") }, { value: "system", label: t("settings.themeSystem") }]} onchange={(v) => (draft.theme = v)} />{/snippet}
        {@render row(t("settings.theme"), undefined, a1)}
        {#snippet a2()}<Segmented label={t("settings.reducedMotion")} value={draft.reducedMotion} options={[{ value: "system", label: t("settings.followWindows") }, { value: "on", label: t("settings.reduce") }, { value: "off", label: t("settings.full") }]} onchange={(v) => (draft.reducedMotion = v)} />{/snippet}
        {@render row(t("settings.motion"), t("settings.motionHint"), a2)}
        {#snippet a3()}<input id="us" type="range" min="0.8" max="1.5" step="0.05" bind:value={draft.uiScale} class="range" /><span class="unit num">{Math.round(draft.uiScale * 100)}%</span>{/snippet}
        {@render row(t("settings.uiScale"), t("settings.uiScaleHint"), a3, undefined, "us")}
        {#snippet a4()}<input id="fs" type="range" min="0.9" max="1.3" step="0.05" bind:value={draft.fontScale} class="range" /><span class="unit num">{Math.round(draft.fontScale * 100)}%</span>{/snippet}
        {@render row(t("settings.textSize"), undefined, a4, undefined, "fs")}
        <div class="kbd panel">
          <b>{t("settings.keyboard")}</b>
          <span><kbd>Tab</kbd> {t("settings.kbMove")} · <kbd>Enter</kbd> {t("settings.kbActivate")} · <kbd>Esc</kbd> {t("settings.kbClose")} · <kbd>Ctrl</kbd>+<kbd>1</kbd>…<kbd>9</kbd> {t("settings.kbPages")} · <kbd>←</kbd><kbd>→</kbd> {t("settings.kbSwitch")}</span>
        </div>
      {:else if group === "account"}
        <h2 class="h-section">{t("settings.g.account")}</h2>
        <div class="sw-list"><Switch bind:checked={draft.rememberLogin} label={t("settings.keepSignedIn")} hint={t("settings.keepSignedInHint")} /></div>
        {#snippet s1()}<input id="lan" class="input" maxlength="40" bind:value={draft.lastAccountName} aria-invalid={!!errors.lastAccountName} />{/snippet}
        {@render row(t("settings.prefilledName"), undefined, s1, errors.lastAccountName, "lan")}
      {:else}
        <h2 class="h-section">{t("settings.g.advanced")}</h2>
        {#snippet v1()}<select id="ll" class="input" bind:value={draft.logLevel}><option value="info">Info</option><option value="debug">Debug</option><option value="trace">Trace</option></select>{/snippet}
        {@render row(t("settings.logLevel"), t("settings.logLevelHint"), v1, undefined, "ll")}
        {#snippet v2()}<input id="lr" class="input mono" bind:value={draft.libraryRoot} aria-invalid={!!errors.libraryRoot} />{/snippet}
        {@render row(t("settings.library"), t("settings.libraryHint"), v2, errors.libraryRoot, "lr")}
        {#snippet v3()}<span class="dim">{t("settings.hidden", { n: draft.dismissedNotices.length })}</span><button class="btn sm" disabled={!draft.dismissedNotices.length} onclick={() => (draft.dismissedNotices = [])}>{t("settings.showAgain")}</button>{/snippet}
        {@render row(t("settings.dismissed"), undefined, v3)}
        {#snippet v4()}<span class="mono dim">{draft.window.w}×{draft.window.h}{draft.window.maximized ? ` · ${t("settings.maximized")}` : ""} · {t("settings.schema", { v: draft.schemaVersion })}</span>{/snippet}
        {@render row(t("settings.window"), t("settings.windowHint"), v4)}
        <div class="tray">
          <div class="tray-l"><b>{t("settings.tray")}</b><span class="dim">{t("settings.trayHint")}</span></div>
          <ul class="tray-menu" aria-label={t("settings.trayPreview")}>
            {#each engine.trayMenu as item, i}
              <li class:sep={i === 3 || i === 5}>{item}</li>
            {/each}
          </ul>
        </div>
        <div class="danger-zone">
          <div><b>{t("settings.uninstall")}</b><span class="dim">{t("settings.uninstallHint")}</span></div>
          <button class="btn danger" onclick={() => (app.dialog = { kind: "uninstall" })}><Icon name="trash" size={15} />{t("settings.uninstallBtn")}</button>
        </div>
      {/if}
    </section>
  </div>

  {#if dirty}
    <div class="savebar panel strong" transition:fly={{ y: 20, duration: 200 }} role="region" aria-label={t("settings.unsaved")}>
      {#if errCount}<Icon name="alert" size={17} /><span class="err">{tn("settings.fieldsNeedAttention", errCount)}</span>{:else}<Icon name="info" size={17} /><span>{t("settings.unsavedLong")}</span>{/if}
      <span class="grow"></span>
      <button class="btn ghost" onclick={() => (draft = structuredClone($state.snapshot(app.settings!)) as FullSettings)}>{t("settings.revert")}</button>
      <button class="btn gold" disabled={!!errCount || saving} onclick={save}>{saving ? t("settings.saving") : t("settings.save")}</button>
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
  .h-sub { margin: 22px 0 6px; font-size: 1rem; font-weight: 600; }
  .wine-status { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 10px 0 4px; }
  .wine-status .mono { overflow-wrap: anywhere; font-size: 0.86rem; }
  .hint-line { margin: 4px 0 0; font-size: 0.86rem; overflow-wrap: anywhere; }
  .pathrow { display: flex; gap: 8px; flex: 1; min-width: 0; }
  .pathrow .input { flex: 1; min-width: 0; }
  .pathrow .btn { --h: 36px; }
  .exerow { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .exe-starts { display: inline-flex; align-items: center; gap: 6px; color: var(--text-2); font-size: 0.86rem; }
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
