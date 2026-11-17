<script lang="ts">
  import { errHelp } from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CommandError, ErrorCodeHelp, FullSettings } from "$lib/engine";
  import Icon from "./Icon.svelte";
  import Markdown from "./Markdown.svelte";
  import Modal from "./Modal.svelte";
  import Switch from "./Switch.svelte";

  const d = $derived(app.dialog);
  const close = () => (app.dialog = null);

  // error dialog: code + plain-language fix + copy
  let help = $state<ErrorCodeHelp | null>(null);
  let showDetails = $state(false);
  $effect(() => {
    if (d?.kind === "error") void engine.errorHelp(d.error.code).then((h) => (help = h));
  });
  async function copyError() {
    if (d?.kind !== "error") return;
    const txt = `${d.error.code}: ${d.error.message}${d.error.step ? ` (step: ${d.error.step})` : ""}\n${d.error.details ?? ""}`;
    try {
      await navigator.clipboard.writeText(txt);
      app.toast("success", t("dlg.errCopied"));
    } catch {
      app.toast("warn", t("dlg.noClipboard"));
    }
  }

  // repair
  let restoreUserEditable = $state(false);
  let restoreToggles = $state(true);

  // launch prompt
  let launchChoice = $state<FullSettings["launchBehavior"]>("minimize");
  let remember = $state(true);

  // close prompt
  let closeChoice = $state<"close" | "minimize" | "tray">("tray");
  let rememberClose = $state(true);

  // uninstall: the engine keeps or removes WTF, Screenshots and Interface together (bb_client::service::uninstall)
  let keepUserData = $state(true);

  let busy = $state(false);
</script>

{#if d?.kind === "error"}
  <Modal title={help ? errHelp(help).title : t("dlg.errTitle")} eyebrow={t("dlg.errEyebrow", { code: d.error.code })} tone="danger" onclose={close} width={560}>
    <p class="lead">{d.error.message}</p>
    {#if help}
      <div class="fix"><Icon name="info" size={18} /><div><b>{t("dlg.howToFix")}</b><p>{errHelp(help).fix}</p></div></div>
    {/if}
    {#if d.error.step}<p class="dim small">{t("dlg.failedDuring")} <span class="mono">{d.error.step}</span></p>{/if}
    {#if d.error.details}
      <button class="btn ghost sm" aria-expanded={showDetails} onclick={() => (showDetails = !showDetails)}><Icon name={showDetails ? "chevUp" : "chevDown"} size={14} />{t("dlg.techDetails")}</button>
      {#if showDetails}<pre class="details mono">{d.error.details}</pre>{/if}
    {/if}
    {#snippet actions()}
      <button class="btn ghost" onclick={copyError}><Icon name="copy" size={15} />{t("dlg.copyError")}</button>
      <button class="btn" onclick={() => { close(); app.go("diagnostics"); }}>{t("dlg.exportDiag")}</button>
      <button class="btn" onclick={() => (app.dialog = { kind: "repair" })}><Icon name="wrench" size={15} />{t("dlg.repair")}</button>
      <button class="btn gold" data-autofocus onclick={async () => { close(); await engine.engineCheck(); }}>{t("common.retry")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "repair"}
  <Modal title={t("dlg.repairTitle")} eyebrow={t("dlg.repairEyebrow")} tone="warn" onclose={close} width={560}>
    <p>{t("dlg.repairIntro1")} <b>{app.settings?.activeProfile === "hd" ? t("profile.hd") : t("profile.std")}</b> {t("dlg.repairIntro2")}</p>
    <ul class="ticks">
      <li><Icon name="check" size={15} />{t("dlg.repairTick1")}</li>
      <li><Icon name="check" size={15} />{t("dlg.repairTick2")}</li>
      <li><Icon name="alert" size={15} />{t("dlg.repairTick3")}</li>
    </ul>
    <div class="opts">
      <Switch bind:checked={restoreToggles} label={t("dlg.restoreToggles")} hint={t("dlg.restoreTogglesHint")} />
      <Switch bind:checked={restoreUserEditable} label={t("dlg.resetEditable")} hint={t("dlg.resetEditableHint")} />
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.cancel")}</button>
      <button class="btn gold" data-autofocus onclick={async () => { close(); await app.attempt(() => engine.engineRepair({ restoreToggles, restoreUserEditable })); app.go("game"); }}><Icon name="wrench" size={15} />{t("dlg.startRepair")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "launch-prompt"}
  <Modal title={t("dlg.launchTitle")} eyebrow={t("dlg.launchEyebrow")} onclose={close} width={520}>
    <p>{t("dlg.launchIntro")}</p>
    <div class="choices" role="radiogroup" aria-label={t("settings.whenGameStarts")}>
      {#each [["minimize", t("behavior.minimize"), t("dlg.minimizeHint")], ["tray", t("behavior.tray"), t("dlg.trayHint")], ["keep-open", t("behavior.keepOpen"), t("dlg.keepOpenHint")], ["close", t("dlg.closeLauncher"), t("dlg.closeHint")]] as const as [v, l, h]}
        <button class="choice" role="radio" aria-checked={launchChoice === v} onclick={() => (launchChoice = v)}><b>{l}</b><span>{h}</span></button>
      {/each}
    </div>
    <label class="chk"><input type="checkbox" bind:checked={remember} /> {t("dlg.rememberChoice")}</label>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.cancel")}</button>
      <button class="btn gold lg" data-autofocus onclick={() => app.launchAfterPrompt(launchChoice, remember)}><Icon name="play" size={16} />{t("play.play")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "close-prompt"}
  <Modal title={t("dlg.closeTitle")} onclose={close} width={480}>
    <p>{t("dlg.closeIntro")}</p>
    <div class="choices three" role="radiogroup" aria-label={t("dlg.closeBehavior")}>
      {#each [["tray", t("behavior.tray")], ["minimize", t("behavior.minimize")], ["close", t("behavior.quit")]] as const as [v, l]}
        <button class="choice" role="radio" aria-checked={closeChoice === v} onclick={() => (closeChoice = v)}><b>{l}</b></button>
      {/each}
    </div>
    <label class="chk"><input type="checkbox" bind:checked={rememberClose} /> {t("dlg.dontAsk")}</label>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.cancel")}</button>
      <button class="btn gold" onclick={async () => { if (rememberClose) await app.patchSettings({ closeBehavior: closeChoice }); close(); await app.attempt(() => engine.windowAction(closeChoice === "close" ? "quit" : closeChoice === "tray" ? "hide" : "minimize")); }}>{t("common.continue")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "launcher-update"}
  <Modal title={t("launcher.ready", { v: app.launcherUpdate?.version ?? "" })} eyebrow={t("dlg.signedUpdate")} onclose={close} width={520}>
    <p>{t("dlg.luIntro")}</p>
    <div class="notes"><Markdown source={engine.launcherReleaseNotes} /></div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.later")}</button>
      <button class="btn gold" disabled={busy || app.engine?.play === "GameRunning" || app.engine?.play === "Updating"} onclick={async () => { busy = true; await engine.launcherInstall(); busy = false; app.launcherUpdate = { available: false, version: null, downloaded: false }; close(); app.toast("success", t("dlg.luDone")); }}>{busy ? t("dlg.installing") : t("dlg.installRelaunch")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "whats-new"}
  {@const w = app.whatsNew}
  <Modal title={w?.version ? t("dlg.wnTitle", { v: w.version }) : t("dlg.wnTitleNoVer")} eyebrow={w?.previous ? t("dlg.wnFrom", { v: w.previous }) : t("dlg.luDone")} onclose={() => app.dismissWhatsNew()} width={560}>
    {#if w?.notes}
      <div class="notes" data-testid="whats-new-notes"><Markdown source={w.notes} /></div>
    {:else}
      <p>{t("dlg.wnNoNotes1")} <b>{w?.version}</b>. {t("dlg.wnNoNotes2")}</p>
    {/if}
    {#snippet actions()}
      <button class="btn ghost" onclick={async () => { await app.dismissWhatsNew(); app.go("patchnotes"); }}><Icon name="scroll" size={15} />{t("dlg.allPatchNotes")}</button>
      <button class="btn gold" data-autofocus onclick={() => app.dismissWhatsNew()}>{t("common.gotIt")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "rollback"}
  <Modal title={t("dlg.rbTitle", { v: d.version })} eyebrow={t("dlg.versionHistory")} tone="warn" onclose={close} width={500}>
    <p>{t("dlg.rbIntro1")} <b>{d.version}</b> {t("dlg.rbIntro2")}</p>
    <p class="dim small">{t("dlg.rbNote")}</p>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.cancel")}</button>
      <button class="btn gold" onclick={async () => { const v = d.version; close(); try { await engine.rollbackTo(v); } catch (err) { app.dialog = { kind: "error", error: err as CommandError }; return; } if (app.settings) app.settings = { ...app.settings, pinnedVersion: v }; app.toast("info", t("dlg.rbPinned", { v })); app.go("game"); }}><Icon name="history" size={15} />{t("dlg.rollBack")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "crash"}
  <Modal title={t("dlg.crashTitle")} eyebrow={t("dlg.exitCode", { code: String(d.exitCode) })} tone="danger" onclose={close} width={500}>
    <p>{t("dlg.crashIntro")}</p>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.dismiss")}</button>
      <button class="btn" onclick={() => { close(); engine.openFolder("logs"); }}><Icon name="folder" size={15} />{t("dlg.openLogs")}</button>
      <button class="btn gold" onclick={async () => { close(); const p = await app.attempt(() => engine.diagnosticsExport()); if (p) app.toast("success", t("common.savedTo", { path: p })); }}>{t("dlg.exportCrash")}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "uninstall"}
  <Modal title={t("dlg.unTitle")} eyebrow={t("dlg.unEyebrow")} tone="danger" onclose={close} width={520}>
    <p>{t("dlg.unIntro1")} <b>{app.settings?.activeProfile === "hd" ? t("profile.hd") : t("profile.std")}</b>. {t("dlg.unIntro2")}</p>
    <div class="opts">
      <Switch bind:checked={keepUserData} label={t("dlg.keepData")} hint={t("dlg.keepDataHint")} />
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>{t("common.cancel")}</button>
      <button class="btn danger" onclick={async () => { close(); const ok = await app.attempt(async () => { await engine.profileUninstall(app.settings?.activeProfile ?? "pristine", { keepWtf: keepUserData, keepScreenshots: keepUserData, keepAddons: keepUserData }); return true; }); if (ok) app.toast("success", t("dlg.profileRemoved")); }}><Icon name="trash" size={15} />{t("dlg.uninstall")}</button>
    {/snippet}
  </Modal>
{/if}

<style>
  .lead { color: var(--text); font-size: 1rem; margin-top: 4px; }
  .fix { display: flex; gap: 12px; padding: 12px 14px; border-radius: var(--r-s); background: var(--surface); border-left: 3px solid var(--accent); margin: 12px 0; }
  .fix :global(svg) { color: var(--accent); flex: none; }
  .fix b { color: var(--text); font-size: 0.92rem; }
  .fix p { margin: 2px 0 0; color: var(--text-2); }
  .small { font-size: 0.84rem; }
  .details { margin: 8px 0 0; padding: 12px; border-radius: var(--r-s); background: var(--bg); white-space: pre-wrap; color: var(--text-2); user-select: text; }
  .ticks { list-style: none; padding: 0; margin: 12px 0; display: grid; gap: 8px; }
  .ticks li { position: relative; padding-left: 26px; }
  .ticks :global(svg) { position: absolute; left: 0; top: 3px; color: var(--ok); }
  .ticks :global(svg.warn), .ticks li:last-child :global(svg) { color: var(--warn); }
  .opts { display: grid; gap: 14px; margin-top: 14px; padding: 14px; border-radius: var(--r-s); background: var(--surface); }
  .choices { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 14px 0; }
  .choices.three { grid-template-columns: repeat(3, 1fr); }
  .choice { display: grid; gap: 2px; padding: 14px; border-radius: var(--r-s); text-align: left; border: 1px solid transparent; background: var(--surface); color: var(--text-2); font-size: 0.84rem; }
  .choice b { color: var(--text); font-size: 0.98rem; font-family: var(--f-head); }
  .choice:hover { background: var(--control); }
  .choice[aria-checked="true"] { border-color: var(--accent); background: var(--accent-tint); }
  .chk { display: flex; align-items: center; gap: 8px; font-size: 0.9rem; color: var(--text-2); }
  .chk input { accent-color: var(--primary); width: 16px; height: 16px; }
  .notes { padding: 4px 14px; border-radius: var(--r-s); background: var(--surface); margin-top: 10px; }
</style>
