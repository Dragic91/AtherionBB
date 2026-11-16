<script lang="ts">
  // The primary action (LAUNCHER.md §2.6), Battle.net style: a solid blue button with an attached gear segment
  // (game options), and the version / progress line underneath.
  import { app, progressPct } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { ago, bytes, clock, duration, rate } from "$lib/format";
  import Icon from "./Icon.svelte";
  import Popover from "./Popover.svelte";

  const e = $derived(app.engine);
  const p = $derived(e?.progress ?? null);
  const pct = $derived(progressPct(p));

  type View = { label: string; disabled: boolean; tone: "blue" | "grey"; aria: string };
  const view = $derived.by<View>(() => {
    if (!e) return { label: "…", disabled: true, tone: "grey", aria: "Loading" };
    switch (e.play) {
      case "NoProfile": return { label: "Install", disabled: false, tone: "blue", aria: "Install Atherion" };
      case "Checking": return { label: "Checking…", disabled: true, tone: "grey", aria: "Checking files" };
      case "UpdateAvailable": return { label: "Update", disabled: false, tone: "blue", aria: `Update to ${e.targetVersion}, ${bytes(e.updateBytes)}` };
      case "Updating": {
        const ph = p?.phase;
        const busy = ph === "applying" || ph === "committing" || ph === "verifying" || ph === "staging";
        return { label: busy ? (ph === "verifying" ? "Verifying…" : "Applying…") : "Pause", disabled: busy, tone: "grey", aria: busy ? "Applying update" : `Pause update at ${pct} percent` };
      }
      case "Paused": return { label: "Resume", disabled: false, tone: "blue", aria: "Resume update" };
      case "Ready": return { label: "Play", disabled: false, tone: "blue", aria: "Play Atherion" };
      case "Launching": return { label: "Launching…", disabled: true, tone: "blue", aria: "Launching" };
      case "GameRunning": return { label: "Playing", disabled: true, tone: "grey", aria: "Game running" };
      case "Blocked":
        if (e.blocked === "login") return { label: "Log In", disabled: false, tone: "blue", aria: "Log in" };
        if (e.blocked === "launcher-update") return { label: "Update Launcher", disabled: false, tone: "blue", aria: "Update the launcher" };
        return { label: "Play Offline", disabled: false, tone: "grey", aria: "Play offline" };
      case "Error": return { label: "Retry", disabled: false, tone: "blue", aria: "Retry" };
    }
  });

  const phaseText = $derived(
    e?.play === "Paused" ? "Paused" :
    e?.play === "Checking" ? "Checking files" :
    p?.phase === "repairing" ? "Repairing files" :
    p?.phase === "downloading" ? `Downloading ${e?.targetVersion ?? ""}` :
    p?.phase === "verifying" ? "Verifying downloads" :
    p?.phase === "applying" || p?.phase === "staging" ? "Applying update" :
    p?.phase === "committing" ? "Finishing" : ""
  );
  const showProgress = $derived((e?.play === "Updating" || e?.play === "Paused" || e?.play === "Checking") && !!p);

  async function verify(close: () => void) {
    close();
    app.toast("info", "Verifying files…");
    const r = await app.attempt(() => engine.engineVerify());
    if (!r) return;
    app.toast(r.missing.length || r.modified.length ? "warn" : "success", `${r.ok.toLocaleString("en-US")} OK · ${r.modified.length} modified · ${r.missing.length} missing`);
  }
</script>

<div class="play">
  <div class="btns {view.tone}">
    <button class="main" disabled={view.disabled} aria-label={view.aria} onclick={() => app.primary()}>{view.label}</button>
    <span class="div" aria-hidden="true"></span>
    <Popover label="Game options" width={260} buttonClass="opts">
      {#snippet trigger()}<Icon name="gear" size={22} stroke={2} />{/snippet}
      {#snippet children(close)}
        <button class="mi" onclick={() => verify(close)}><Icon name="shield" size={16} /><span class="grow">Scan and repair: verify files</span></button>
        <button class="mi" onclick={() => { close(); app.dialog = { kind: "repair" }; }}><Icon name="wrench" size={16} /><span class="grow">Repair…</span></button>
        <button class="mi" onclick={() => { close(); app.go("settings"); }}><Icon name="gear" size={16} /><span class="grow">Game settings &amp; launch options</span></button>
        <button class="mi" onclick={async () => { close(); const r = await app.attempt(() => engine.clearWdbCache()); if (r) app.toast("success", `WDB cache cleared · ${bytes(r.freedBytes)} freed`); }}><Icon name="trash" size={16} /><span class="grow">Clear WDB cache</span></button>
        <div class="mi-sep"></div>
        <button class="mi" onclick={() => { close(); void app.attempt(() => engine.openFolder("game")); }}><Icon name="folder" size={16} /><span class="grow">Show in Explorer</span></button>
        <button class="mi" onclick={() => { close(); app.wizardOpen = true; }}><Icon name="swap" size={16} /><span class="grow">Change game location…</span></button>
        <button class="mi" onclick={() => { close(); app.go("patchnotes"); }}><Icon name="history" size={16} /><span class="grow">Version history &amp; roll back</span></button>
        <button class="mi" onclick={() => { close(); app.patchSettings({ ascensionHdPatches: !app.settings?.ascensionHdPatches }); }} role="menuitemcheckbox" aria-checked={app.settings?.ascensionHdPatches ?? true}><Icon name="image" size={16} /><span class="grow">HD patches</span>{#if app.settings?.ascensionHdPatches}<Icon name="check" size={16} />{/if}</button>
      {/snippet}
    </Popover>
  </div>

  {#if showProgress && p}
    <div class="prog" aria-live="polite">
      <div class="p1"><span>{phaseText}</span><span class="num">{pct}%</span></div>
      <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={pct} aria-label="Update progress">
        <span class="fill" class:paused={e?.play === "Paused"} style:width={`${pct}%`}></span>
      </div>
      <div class="p2 num">
        {#if p.phase === "checking"}
          {p.filesDone.toLocaleString("en-US")} / {p.filesTotal.toLocaleString("en-US")} files
        {:else}
          {bytes(p.bytesDone).replace(" MB", "")} / {bytes(p.bytesTotal)}{#if e?.play === "Updating" && p.rateBps > 0}{" · "}{rate(p.rateBps)} · {duration(p.etaSec)} left{/if}
        {/if}
      </div>
      <div class="file mono" title={p.current[0]}>{p.current[0] ?? ""}</div>
    </div>
  {:else if e?.play === "UpdateAvailable"}
    <div class="meta">Update {e.targetVersion} · {e.updateFiles} files · {bytes(e.updateBytes)}</div>
  {:else if e?.play === "GameRunning"}
    <div class="meta num">In game for {clock((app.now - (e.gameStartedAt ?? app.now)) / 1000)}</div>
  {:else if e?.play === "Error"}
    <div class="meta err">{e.error?.code ?? "Error"}: {e.error?.message ?? "the last operation failed"} · <button class="lnk" onclick={() => e?.error && (app.dialog = { kind: "error", error: e.error })}>Details</button></div>
  {:else if e?.play === "NoProfile"}
    <div class="meta">Install the game to get started: the launcher downloads it and keeps it up to date.</div>
  {:else if e?.play === "Blocked"}
    <div class="meta warn">{e.blocked === "login" ? "Log in to download updates." : e.blocked === "launcher-update" ? "This release needs a newer launcher." : "Update server unreachable — offline mode."}</div>
  {:else}
    <div class="meta num" title={e?.lastVerifiedAt ? `Files verified ${ago(e.lastVerifiedAt, app.now)}` : undefined}>Version {e?.installedVersion ?? "—"}{#if e?.lastVerifiedAt}{" · "}verified {ago(e.lastVerifiedAt, app.now)}{/if}</div>
  {/if}
</div>

<style>
  .play { display: grid; gap: 10px; }
  .btns { display: flex; height: 56px; border-radius: var(--r-s); overflow: hidden; background: var(--primary); transition: background var(--t-fast); }
  .btns.grey { background: var(--control); }
  .main { flex: 1; min-width: 0; border: 0; background: none; color: var(--on-primary); font-family: var(--f-head); font-weight: 700; font-size: 1.5rem; letter-spacing: 0.005em; }
  .main:hover:not(:disabled) { background: var(--primary-hover); }
  .grey .main:hover:not(:disabled) { background: var(--control-hover); }
  .main:active:not(:disabled) { background: var(--primary-active); }
  .main:disabled { cursor: default; color: rgba(255, 255, 255, 0.75); }
  .div { width: 1px; background: rgba(255, 255, 255, 0.35); }
  .btns :global(.pop) { display: flex; }
  .btns :global(.opts) { width: 52px; height: 56px; border: 0; background: none; color: var(--on-primary); display: grid; place-items: center; }
  .btns :global(.opts:hover) { background: var(--primary-hover); }
  .grey :global(.opts:hover) { background: var(--control-hover); }
  .meta { font-size: 0.9rem; color: var(--text-3); }
  .meta.err { color: var(--err-text); }
  .meta.warn { color: var(--warn); }
  .lnk { padding: 0; border: 0; background: none; color: var(--link); text-decoration: underline; font-size: inherit; }
  .prog { display: grid; gap: 5px; }
  .p1 { display: flex; justify-content: space-between; font-size: 0.92rem; font-weight: 600; color: var(--text); }
  .bar { height: 4px; border-radius: 2px; background: rgba(255, 255, 255, 0.12); overflow: hidden; }
  .fill { display: block; height: 100%; background: var(--accent); transition: width 0.25s linear; }
  .fill.paused { background: var(--text-3); }
  .p2 { font-size: 0.84rem; color: var(--text-2); }
  .file { font-size: 0.74rem; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
