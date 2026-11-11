<script lang="ts">
  // The forged-ingot primary button (LAUNCHER.md §2.6). Gold metal with engraved label, molten
  // fill while updating, idle forge-glow when ready, and a spark burst on press.
  import { app, progressPct } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { bytes, clock, duration } from "$lib/format";
  import Icon from "./Icon.svelte";
  import Popover from "./Popover.svelte";

  const e = $derived(app.engine);
  const pct = $derived(progressPct(e?.progress));

  const view = $derived.by(() => {
    if (!e) return { label: "…", sub: "", disabled: true, tone: "gold", aria: "Loading" };
    switch (e.play) {
      case "NoProfile": return { label: "Install", sub: "Set up Bronzebeard", disabled: false, tone: "gold", aria: "Install Bronzebeard" };
      case "Checking": return { label: "Checking", sub: "Verifying your files…", disabled: true, tone: "iron", aria: "Checking files" };
      case "UpdateAvailable": return { label: "Update", sub: `${bytes(e.updateBytes)} · release ${e.targetVersion}`, disabled: false, tone: "gold", aria: `Update to ${e.targetVersion}, ${bytes(e.updateBytes)}` };
      case "Updating": {
        const ph = e.progress?.phase;
        const word = ph === "verifying" ? "Verifying" : ph === "applying" || ph === "committing" ? "Applying" : ph === "repairing" ? "Repairing" : "Updating";
        return { label: word, sub: `${pct}% · ${duration(e.progress?.etaSec ?? 0)} left · click to pause`, disabled: ph === "applying" || ph === "committing", tone: "molten", aria: `${word} ${pct} percent. Pause` };
      }
      case "Paused": return { label: "Resume", sub: `Paused at ${pct}%`, disabled: false, tone: "gold", aria: "Resume update" };
      case "Ready": return { label: "Play", sub: `Bronzebeard ${e.installedVersion} · ${app.settings?.activeProfile === "hd" ? "Ultra-HD" : "Standard"}`, disabled: false, tone: "gold ready", aria: "Play Bronzebeard" };
      case "Launching": return { label: "Launching", sub: "Writing realmlist · starting client", disabled: true, tone: "gold", aria: "Launching" };
      case "GameRunning": return { label: "In game", sub: `Playing for ${clock((app.now - (e.gameStartedAt ?? app.now)) / 1000)}`, disabled: true, tone: "iron", aria: "Game running" };
      case "Blocked":
        if (e.blocked === "login") return { label: "Sign in", sub: "Login required to update", disabled: false, tone: "gold", aria: "Sign in" };
        if (e.blocked === "launcher-update") return { label: "Update launcher", sub: "Required before this release", disabled: false, tone: "gold", aria: "Update the launcher" };
        return { label: "Play offline", sub: "Feed unreachable", disabled: false, tone: "iron", aria: "Play offline" };
      case "Error": return { label: "Retry", sub: `${e.error?.code ?? "Error"} · see details`, disabled: false, tone: "danger", aria: "Retry" };
    }
  });

  let sparks = $state<{ id: number; dx: number; dy: number; d: number; s: number }[]>([]);
  function burst() {
    if (app.reducedMotion) return;
    const n = 18;
    const fresh = Array.from({ length: n }, (_, i) => {
      const a = (-Math.PI / 2) + (Math.random() - 0.5) * Math.PI * 1.25;
      const r = 50 + Math.random() * 90;
      return { id: Date.now() + i, dx: Math.cos(a) * r, dy: Math.sin(a) * r * 0.9, d: 550 + Math.random() * 500, s: 2 + Math.random() * 3 };
    });
    sparks = fresh;
    setTimeout(() => (sparks = []), 1200);
  }
  async function click() {
    burst();
    await app.primary();
  }
</script>

<div class="wrap">
  <div class="ingot {view.tone}" class:disabled={view.disabled}>
    {#if e?.play === "Updating"}
      <div class="melt" style:width={`${pct}%`}></div>
    {/if}
    <button class="main" disabled={view.disabled} onclick={click}>
      <span class="label">{view.label}</span>
      <span class="sub">{view.sub}</span>
    </button>
    <span class="groove" aria-hidden="true"></span>
    <Popover label="Game options" width={252} up buttonClass="play-opts">
      {#snippet trigger()}<Icon name="gear" size={19} />{/snippet}
      {#snippet children(close)}
        <div class="mi-head">Game</div>
        <button class="mi" onclick={async () => { close(); app.toast("info", "Verifying files…"); const r = await engine.engineVerify(); app.toast(r.missing.length || r.modified.length ? "warn" : "success", `${r.ok.toLocaleString("en-US")} OK · ${r.modified.length} modified · ${r.missing.length} missing`); }}><Icon name="check" size={16} /><span class="grow">Verify files</span></button>
        <button class="mi" onclick={() => { close(); app.dialog = { kind: "repair" }; }}><Icon name="wrench" size={16} /><span class="grow">Repair…</span></button>
        <button class="mi" onclick={() => { close(); app.go("settings"); }}><Icon name="spark" size={16} /><span class="grow">Launch options</span></button>
        <button class="mi" onclick={async () => { close(); const r = await engine.clearWdbCache(); app.toast("success", `WDB cache cleared · ${bytes(r.freedBytes)} freed`); }}><Icon name="trash" size={16} /><span class="grow">Clear WDB cache</span></button>
        <div class="mi-sep"></div>
        <button class="mi" onclick={() => { close(); engine.openFolder("game"); }}><Icon name="folder" size={16} /><span class="grow">Open game folder</span></button>
        <button class="mi" onclick={() => { close(); app.wizardOpen = true; }}><Icon name="swap" size={16} /><span class="grow">Change game location…</span></button>
        <button class="mi" onclick={() => { close(); app.go("patchnotes"); }}><Icon name="history" size={16} /><span class="grow">Version history & roll back</span></button>
      {/snippet}
    </Popover>
    <div class="sparks" aria-hidden="true">
      {#each sparks as s (s.id)}
        <i style:--dx={`${s.dx}px`} style:--dy={`${s.dy}px`} style:--d={`${s.d}ms`} style:--s={`${s.s}px`}></i>
      {/each}
    </div>
  </div>
</div>

<style>
  .wrap { position: relative; }
  .ingot {
    position: relative;
    display: flex;
    height: 68px;
    border-radius: 9px;
    padding: 3px;
    background: linear-gradient(180deg, #4a2c10, #1a0f05);
    box-shadow: 0 0 0 1px rgba(255, 210, 140, 0.25), 0 12px 30px -10px rgba(0, 0, 0, 0.9), 0 0 0 1px #000 inset;
    isolation: isolate;
  }
  .ingot::before {
    content: "";
    position: absolute;
    inset: 3px;
    border-radius: 7px;
    background: var(--metal-gold);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7), inset 0 -3px 0 rgba(80, 40, 6, 0.45), inset 0 0 0 1px rgba(255, 240, 200, 0.35);
    z-index: -1;
    transition: filter var(--t);
  }
  /* sweeping light across the metal */
  .ingot::after {
    content: "";
    position: absolute;
    inset: 3px;
    border-radius: 7px;
    background: linear-gradient(105deg, transparent 35%, rgba(255, 255, 240, 0.55) 48%, transparent 60%);
    background-size: 250% 100%;
    background-position: 130% 0;
    mix-blend-mode: soft-light;
    pointer-events: none;
    z-index: 2;
  }
  .ingot:hover:not(.disabled)::after { animation: sweep 1.1s var(--ease); }
  @keyframes sweep { from { background-position: 130% 0; } to { background-position: -30% 0; } }
  .ingot:hover:not(.disabled)::before { filter: brightness(1.1) saturate(1.08); }
  .ingot:hover:not(.disabled) { box-shadow: 0 0 0 1px rgba(255, 220, 150, 0.5), 0 12px 34px -8px rgba(0, 0, 0, 0.9), 0 0 34px -4px rgba(255, 150, 60, 0.6); }
  .ingot.ready { animation: forgeglow 3.2s ease-in-out infinite; }
  @keyframes forgeglow {
    0%, 100% { box-shadow: 0 0 0 1px rgba(255, 210, 140, 0.3), 0 12px 30px -10px rgba(0, 0, 0, 0.9), 0 0 18px -6px rgba(255, 150, 60, 0.4); }
    50% { box-shadow: 0 0 0 1px rgba(255, 220, 150, 0.55), 0 12px 30px -10px rgba(0, 0, 0, 0.9), 0 0 40px -2px rgba(255, 150, 60, 0.7); }
  }
  .ingot.iron::before { background: var(--metal-iron); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), inset 0 0 0 1px rgba(255, 230, 190, 0.12); }
  .ingot.molten::before { background: linear-gradient(180deg, #3a3f46, #1a1d21); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1); }
  .ingot.danger::before { background: linear-gradient(180deg, #f5b19c 0%, #d0563c 40%, #8a2414 70%, #c24a30 100%); }
  .melt {
    position: absolute;
    left: 3px;
    top: 3px;
    bottom: 3px;
    border-radius: 7px 3px 3px 7px;
    background: linear-gradient(180deg, #ffd27e 0%, #ff9a3c 40%, #d4561c 75%, #ff8a3d 100%);
    box-shadow: 0 0 20px rgba(255, 130, 50, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.6);
    transition: width 0.3s linear;
    z-index: -1;
    max-width: calc(100% - 6px);
  }
  .melt::after {
    content: "";
    position: absolute;
    inset: 0;
    background: repeating-linear-gradient(115deg, rgba(255, 255, 255, 0.0) 0 10px, rgba(255, 255, 255, 0.18) 10px 20px);
    animation: flow 1s linear infinite;
    border-radius: inherit;
  }
  @keyframes flow { to { background-position: 46px 0; } }
  .main {
    flex: 1;
    min-width: 0;
    display: grid;
    align-content: center;
    justify-items: center;
    gap: 1px;
    border: 0;
    background: none;
    border-radius: 7px;
    color: #2a1606;
    padding: 0 8px;
  }
  .main:active:not(:disabled) { transform: translateY(1px); }
  .main:disabled { cursor: default; }
  .label {
    font-family: var(--f-display);
    font-weight: 900;
    font-size: 1.85rem;
    line-height: 1;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #2b1505;
    text-shadow: 0 1px 0 rgba(255, 244, 210, 0.75), 0 -1px 0 rgba(90, 40, 0, 0.35);
    padding-left: 0.14em;
  }
  .sub { font-size: 0.72rem; font-weight: 650; color: rgba(52, 26, 6, 0.85); letter-spacing: 0.02em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .iron .label, .molten .label { color: var(--gold-100); text-shadow: 0 2px 6px rgba(0, 0, 0, 0.9); }
  .iron .sub, .molten .sub { color: var(--text-2); }
  .molten .sub { color: #fff2dc; text-shadow: 0 1px 3px rgba(0, 0, 0, 0.9); }
  .molten .label { color: #fff7e6; }
  .danger .label { color: #2a0703; text-shadow: 0 1px 0 rgba(255, 220, 210, 0.6); }
  .danger .sub { color: rgba(42, 7, 3, 0.85); }
  .groove { width: 2px; margin: 10px 0; background: linear-gradient(180deg, transparent, rgba(60, 28, 4, 0.6), transparent); box-shadow: 1px 0 0 rgba(255, 240, 200, 0.35); }
  :global(.play-opts) {
    width: 52px;
    height: 100%;
    border: 0;
    border-radius: 0 7px 7px 0;
    background: none;
    color: #3a1d06;
    display: grid;
    place-items: center;
  }
  .iron :global(.play-opts), .molten :global(.play-opts) { color: var(--gold-100); }
  .ingot :global(.pop) { height: 100%; }
  :global(.play-opts:hover) { background: rgba(255, 255, 255, 0.12); }
  .sparks { position: absolute; left: 40%; top: 40%; pointer-events: none; z-index: 5; }
  .sparks i {
    position: absolute;
    width: var(--s);
    height: var(--s);
    border-radius: 50%;
    background: radial-gradient(circle, #fff7d6 0%, #ffb257 45%, rgba(255, 110, 40, 0) 70%);
    box-shadow: 0 0 8px #ff9a3c;
    animation: fly var(--d) cubic-bezier(0.1, 0.7, 0.3, 1) forwards;
  }
  @keyframes fly {
    0% { transform: translate(0, 0) scale(1.4); opacity: 1; }
    100% { transform: translate(var(--dx), var(--dy)) scale(0.2); opacity: 0; }
  }
</style>
