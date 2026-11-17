<script lang="ts">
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
      app.toast("success", "Error copied to clipboard");
    } catch {
      app.toast("warn", "Clipboard not available");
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
  <Modal title={help?.title ?? "Something went wrong"} eyebrow={`Error ${d.error.code}`} tone="danger" onclose={close} width={560}>
    <p class="lead">{d.error.message}</p>
    {#if help}
      <div class="fix"><Icon name="info" size={18} /><div><b>How to fix it</b><p>{help.fix}</p></div></div>
    {/if}
    {#if d.error.step}<p class="dim small">Failed during: <span class="mono">{d.error.step}</span></p>{/if}
    {#if d.error.details}
      <button class="btn ghost sm" aria-expanded={showDetails} onclick={() => (showDetails = !showDetails)}><Icon name={showDetails ? "chevUp" : "chevDown"} size={14} />Technical details</button>
      {#if showDetails}<pre class="details mono">{d.error.details}</pre>{/if}
    {/if}
    {#snippet actions()}
      <button class="btn ghost" onclick={copyError}><Icon name="copy" size={15} />Copy error</button>
      <button class="btn" onclick={() => { close(); app.go("diagnostics"); }}>Export diagnostics</button>
      <button class="btn" onclick={() => (app.dialog = { kind: "repair" })}><Icon name="wrench" size={15} />Repair</button>
      <button class="btn gold" data-autofocus onclick={async () => { close(); await engine.engineCheck(); }}>Retry</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "repair"}
  <Modal title="Repair Atherion" eyebrow="Verify + restore" tone="warn" onclose={close} width={560}>
    <p>Repair checks every file of the <b>{app.settings?.activeProfile === "hd" ? "Ultra-HD" : "Standard"}</b> profile against the signed release and restores what differs. It runs as one transaction: if anything fails, nothing changes.</p>
    <ul class="ticks">
      <li><Icon name="check" size={15} />Missing and modified game files are restored</li>
      <li><Icon name="check" size={15} />Your WTF settings, SavedVariables, screenshots and your own add-ons are <b>never</b> touched</li>
      <li><Icon name="alert" size={15} />Replaced DLLs (e.g. a custom <span class="mono">d3d9.dll</span>) are put back to ours</li>
    </ul>
    <div class="opts">
      <Switch bind:checked={restoreToggles} label="Restore disabled patches (.DISABLED)" hint="Re-enables MPQ patches and DLLs you renamed to .DISABLED" />
      <Switch bind:checked={restoreUserEditable} label="Also reset user-editable files" hint="dxvk.conf and other files you may have tuned" />
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn gold" data-autofocus onclick={async () => { close(); await app.attempt(() => engine.engineRepair({ restoreToggles, restoreUserEditable })); app.go("game"); }}><Icon name="wrench" size={15} />Start repair</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "launch-prompt"}
  <Modal title="While you play…" eyebrow="First launch" onclose={close} width={520}>
    <p>What should the launcher do once Atherion starts? It always comes back when the game closes.</p>
    <div class="choices" role="radiogroup" aria-label="When the game starts">
      {#each [["minimize", "Minimize", "Stays on the taskbar"], ["tray", "Send to tray", "Hidden next to the clock"], ["keep-open", "Keep open", "Stays where it is"], ["close", "Close", "Quit the launcher"]] as const as [v, l, h]}
        <button class="choice" role="radio" aria-checked={launchChoice === v} onclick={() => (launchChoice = v)}><b>{l}</b><span>{h}</span></button>
      {/each}
    </div>
    <label class="chk"><input type="checkbox" bind:checked={remember} /> Remember my choice (change it in Settings → General)</label>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn gold lg" data-autofocus onclick={() => app.launchAfterPrompt(launchChoice, remember)}><Icon name="play" size={16} />Play</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "close-prompt"}
  <Modal title="Close the launcher?" onclose={close} width={480}>
    <p>Keep Atherion in the tray to finish downloads in the background and get update and maintenance alerts.</p>
    <div class="choices three" role="radiogroup" aria-label="Close button behaviour">
      {#each [["tray", "Send to tray"], ["minimize", "Minimize"], ["close", "Quit"]] as const as [v, l]}
        <button class="choice" role="radio" aria-checked={closeChoice === v} onclick={() => (closeChoice = v)}><b>{l}</b></button>
      {/each}
    </div>
    <label class="chk"><input type="checkbox" bind:checked={rememberClose} /> Don't ask again</label>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn gold" onclick={async () => { if (rememberClose) await app.patchSettings({ closeBehavior: closeChoice }); close(); await app.attempt(() => engine.windowAction(closeChoice === "close" ? "quit" : closeChoice === "tray" ? "hide" : "minimize")); }}>Continue</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "launcher-update"}
  <Modal title={`Launcher ${app.launcherUpdate?.version ?? ""} is ready`} eyebrow="Signed update" onclose={close} width={520}>
    <p>Downloaded and signature-checked. Installing closes the launcher for a few seconds and reopens it. It waits if the game or an update is running.</p>
    <div class="notes"><Markdown source={engine.launcherReleaseNotes} /></div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Later</button>
      <button class="btn gold" disabled={busy || app.engine?.play === "GameRunning" || app.engine?.play === "Updating"} onclick={async () => { busy = true; await engine.launcherInstall(); busy = false; app.launcherUpdate = { available: false, version: null, downloaded: false }; close(); app.toast("success", "Launcher updated"); }}>{busy ? "Installing…" : "Install & relaunch"}</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "whats-new"}
  {@const w = app.whatsNew}
  <Modal title={`What's new in ${w?.version ?? "this version"}`} eyebrow={w?.previous ? `Launcher updated from ${w.previous}` : "Launcher updated"} onclose={() => app.dismissWhatsNew()} width={560}>
    {#if w?.notes}
      <div class="notes" data-testid="whats-new-notes"><Markdown source={w.notes} /></div>
    {:else}
      <p>The launcher is now on version <b>{w?.version}</b>. No release notes were published with this update.</p>
    {/if}
    {#snippet actions()}
      <button class="btn ghost" onclick={async () => { await app.dismissWhatsNew(); app.go("patchnotes"); }}><Icon name="scroll" size={15} />All patch notes</button>
      <button class="btn gold" data-autofocus onclick={() => app.dismissWhatsNew()}>Got it</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "rollback"}
  <Modal title={`Roll back to ${d.version}?`} eyebrow="Version history" tone="warn" onclose={close} width={500}>
    <p>The launcher pins this PC to release <b>{d.version}</b> and stops auto-updating until you unpin it. Only the files that differ are changed; your settings stay.</p>
    <p class="dim small">Use this if a new release breaks something for you. The realm may require the newest data — the launcher warns if client and server data differ.</p>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn gold" onclick={async () => { const v = d.version; close(); try { await engine.rollbackTo(v); } catch (err) { app.dialog = { kind: "error", error: err as CommandError }; return; } if (app.settings) app.settings = { ...app.settings, pinnedVersion: v }; app.toast("info", `Pinned to ${v} — installing it now`); app.go("game"); }}><Icon name="history" size={15} />Roll back</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "crash"}
  <Modal title="Atherion closed unexpectedly" eyebrow={`Exit code ${d.exitCode}`} tone="danger" onclose={close} width={500}>
    <p>The game stopped with an error. A diagnostics bundle with the crash log, your launcher log and system info helps the owner find the cause. Nothing is uploaded — you choose where to send it.</p>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Dismiss</button>
      <button class="btn" onclick={() => { close(); engine.openFolder("logs"); }}><Icon name="folder" size={15} />Open logs</button>
      <button class="btn gold" onclick={async () => { close(); const p = await app.attempt(() => engine.diagnosticsExport()); if (p) app.toast("success", `Saved to ${p}`); }}>Export crash logs</button>
    {/snippet}
  </Modal>
{:else if d?.kind === "uninstall"}
  <Modal title="Uninstall this profile?" eyebrow="Clean uninstall" tone="danger" onclose={close} width={520}>
    <p>Removes the files the launcher installed for <b>{app.settings?.activeProfile === "hd" ? "Ultra-HD" : "Standard"}</b>. Your original game folder is never touched.</p>
    <div class="opts">
      <Switch bind:checked={keepUserData} label="Keep my settings, screenshots and add-ons" hint="WTF (keybinds, macros, SavedVariables), Screenshots and Interface (your add-ons) stay in the folder" />
    </div>
    {#snippet actions()}
      <button class="btn ghost" onclick={close}>Cancel</button>
      <button class="btn danger" onclick={async () => { close(); const ok = await app.attempt(async () => { await engine.profileUninstall(app.settings?.activeProfile ?? "pristine", { keepWtf: keepUserData, keepScreenshots: keepUserData, keepAddons: keepUserData }); return true; }); if (ok) app.toast("success", "Profile removed"); }}><Icon name="trash" size={15} />Uninstall</button>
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
