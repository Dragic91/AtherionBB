<script lang="ts">
  import { t, tn } from "$lib/i18n";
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
    if (!e) return { label: "…", disabled: true, tone: "grey", aria: t("common.loading") };
    switch (e.play) {
      case "NoProfile": return { label: t("play.install"), disabled: false, tone: "blue", aria: t("play.installAria") };
      case "Checking": return { label: t("play.checking"), disabled: true, tone: "grey", aria: t("play.checkingFiles") };
      case "UpdateAvailable": return { label: t("play.update"), disabled: false, tone: "blue", aria: t("play.updateAria", { v: e.targetVersion ?? "", size: bytes(e.updateBytes) }) };
      case "Updating": {
        const ph = p?.phase;
        const busy = ph === "applying" || ph === "committing" || ph === "verifying" || ph === "staging";
        return { label: busy ? (ph === "verifying" ? t("play.verifying") : t("play.applying")) : t("play.pause"), disabled: busy, tone: "grey", aria: busy ? t("play.applyingUpdate") : t("play.pauseAria", { pct }) };
      }
      case "Paused": return { label: t("play.resume"), disabled: false, tone: "blue", aria: t("play.resumeAria") };
      case "Ready": return { label: t("play.play"), disabled: false, tone: "blue", aria: t("play.playAria") };
      case "Launching": return { label: t("play.launching"), disabled: true, tone: "blue", aria: t("play.launching") };
      case "GameRunning": return { label: t("play.playing"), disabled: true, tone: "grey", aria: t("play.running") };
      case "Blocked":
        if (e.blocked === "login") return { label: t("play.login"), disabled: false, tone: "blue", aria: t("play.loginAria") };
        if (e.blocked === "launcher-update") return { label: t("play.updateLauncher"), disabled: false, tone: "blue", aria: t("play.updateLauncherAria") };
        return { label: t("play.offline"), disabled: false, tone: "grey", aria: t("play.offlineAria") };
      case "Error": return { label: t("common.retry"), disabled: false, tone: "blue", aria: t("common.retry") };
    }
  });

  const phaseText = $derived(
    e?.play === "Paused" ? t("play.paused") :
    e?.play === "Checking" ? t("play.checkingFiles") :
    p?.phase === "repairing" ? t("play.repairing") :
    p?.phase === "downloading" ? t("play.downloading", { v: e?.targetVersion ?? "" }) :
    p?.phase === "verifying" ? t("play.verifyingDownloads") :
    p?.phase === "applying" || p?.phase === "staging" ? t("play.applyingUpdate") :
    p?.phase === "committing" ? t("play.finishing") : ""
  );
  const showProgress = $derived((e?.play === "Updating" || e?.play === "Paused" || e?.play === "Checking") && !!p);

  /** "1.2 / 3.4 GB": drop the unit of the first value when both share it. */
  function sameUnit(a: string, b: string): string {
    const ua = a.split(" ")[1];
    return ua && ua === b.split(" ")[1] ? a.split(" ")[0] : a;
  }

  async function verify(close: () => void) {
    close();
    app.toast("info", t("play.verifyingFiles"));
    const r = await app.attempt(() => engine.engineVerify());
    if (!r) return;
    app.toast(r.missing.length || r.modified.length ? "warn" : "success", t("play.verifyResult", { ok: r.ok, modified: r.modified.length, missing: r.missing.length }));
  }
</script>

<div class="play">
  <div class="btns {view.tone}">
    <button class="main" disabled={view.disabled} aria-label={view.aria} onclick={() => app.primary()}>{view.label}</button>
    <span class="div" aria-hidden="true"></span>
    <Popover label={t("play.options")} width={260} buttonClass="opts">
      {#snippet trigger()}<Icon name="gear" size={22} stroke={2} />{/snippet}
      {#snippet children(close)}
        <button class="mi" onclick={() => verify(close)}><Icon name="shield" size={16} /><span class="grow">{t("play.scan")}</span></button>
        <button class="mi" onclick={() => { close(); app.dialog = { kind: "repair" }; }}><Icon name="wrench" size={16} /><span class="grow">{t("play.repairMenu")}</span></button>
        <button class="mi" onclick={() => { close(); app.go("settings"); }}><Icon name="gear" size={16} /><span class="grow">{t("play.gameSettings")}</span></button>
        <button class="mi" onclick={async () => { close(); const r = await app.attempt(() => engine.clearWdbCache()); if (r) app.toast("success", t("play.wdbCleared", { size: bytes(r.freedBytes) })); }}><Icon name="trash" size={16} /><span class="grow">{t("play.clearWdb")}</span></button>
        <div class="mi-sep"></div>
        <button class="mi" onclick={() => { close(); void app.attempt(() => engine.openFolder("game")); }}><Icon name="folder" size={16} /><span class="grow">{t("play.showExplorer")}</span></button>
        <button class="mi" onclick={() => { close(); app.wizardOpen = true; }}><Icon name="swap" size={16} /><span class="grow">{t("play.changeLocation")}</span></button>
        <button class="mi" onclick={() => { close(); app.go("patchnotes"); }}><Icon name="history" size={16} /><span class="grow">{t("play.versionHistory")}</span></button>
        <button class="mi" onclick={() => { close(); app.patchSettings({ ascensionHdPatches: !app.settings?.ascensionHdPatches }); }} role="menuitemcheckbox" aria-checked={app.settings?.ascensionHdPatches ?? true}><Icon name="image" size={16} /><span class="grow">{t("play.hdPatches")}</span>{#if app.settings?.ascensionHdPatches}<Icon name="check" size={16} />{/if}</button>
      {/snippet}
    </Popover>
  </div>

  {#if showProgress && p}
    <div class="prog" aria-live="polite">
      <div class="p1"><span>{phaseText}</span><span class="num">{pct}%</span></div>
      <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={pct} aria-label={t("play.progress")}>
        <span class="fill" class:paused={e?.play === "Paused"} style:width={`${pct}%`}></span>
      </div>
      <div class="p2 num">
        {#if p.phase === "checking"}
          {t("play.filesOf", { done: p.filesDone, total: p.filesTotal })}
        {:else}
          {sameUnit(bytes(p.bytesDone), bytes(p.bytesTotal))} / {bytes(p.bytesTotal)}{#if e?.play === "Updating" && p.rateBps > 0}{" · "}{rate(p.rateBps)} · {t("play.left", { t: duration(p.etaSec) })}{/if}
        {/if}
      </div>
      <div class="file mono" title={p.current[0]}>{p.current[0] ?? ""}</div>
    </div>
  {:else if e?.play === "UpdateAvailable"}
    <div class="meta">{t("play.update")} {e.targetVersion} · {tn("common.files", e.updateFiles)} · {bytes(e.updateBytes)}</div>
  {:else if e?.play === "GameRunning"}
    <div class="meta num">{t("play.inGameFor", { t: clock((app.now - (e.gameStartedAt ?? app.now)) / 1000) })}</div>
  {:else if e?.play === "Error"}
    <div class="meta err">{e.error?.code ?? t("common.error")}: {e.error?.message ?? t("play.lastFailed")} · <button class="lnk" onclick={() => e?.error && (app.dialog = { kind: "error", error: e.error })}>{t("common.details")}</button></div>
  {:else if e?.play === "NoProfile"}
    <div class="meta">{t("play.installHint")}</div>
  {:else if e?.play === "Blocked"}
    <div class="meta warn">{e.blocked === "login" ? t("play.blockedLogin") : e.blocked === "launcher-update" ? t("play.blockedLauncher") : t("play.blockedOffline")}</div>
  {:else}
    <div class="meta num" title={e?.lastVerifiedAt ? t("play.filesVerified", { ago: ago(e.lastVerifiedAt, app.now) }) : undefined}>{t("play.version", { v: e?.installedVersion ?? "—" })}{#if e?.lastVerifiedAt}{" · "}{t("play.verifiedAgo", { ago: ago(e.lastVerifiedAt, app.now) })}{/if}</div>
  {/if}
</div>

<style>
  .play { display: grid; gap: 10px; }
  .btns { display: flex; height: 56px; border-radius: var(--r-s); overflow: hidden; background: var(--primary-fill); box-shadow: inset 0 0 0 1px var(--primary-edge), inset 0 0 0 3px rgba(56, 25, 11, 0.25), 0 6px 18px rgba(0, 0, 0, 0.35); transition: background var(--t-fast); }
  .btns.grey { background: var(--control); }
  .main { flex: 1; min-width: 0; border: 0; background: none; color: var(--on-primary); font-family: var(--f-head); font-weight: 700; font-size: 1.5rem; letter-spacing: 0.005em; }
  .main:hover:not(:disabled) { background: rgba(255, 220, 170, 0.1); }
  .grey .main:hover:not(:disabled) { background: var(--control-hover); }
  .main:active:not(:disabled) { background: var(--primary-active); }
  .main:disabled { cursor: default; color: rgba(255, 255, 255, 0.75); }
  .div { width: 1px; background: rgba(255, 255, 255, 0.35); }
  .btns :global(.pop) { display: flex; }
  .btns :global(.opts) { width: 52px; height: 56px; border: 0; background: none; color: var(--on-primary); display: grid; place-items: center; }
  .btns :global(.opts:hover) { background: rgba(255, 220, 170, 0.1); }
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
