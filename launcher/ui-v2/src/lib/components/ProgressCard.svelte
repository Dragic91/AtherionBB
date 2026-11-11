<script lang="ts">
  // Update progress: phase stepper (Download → Verify → Apply), current file, a bar of metal that
  // heats from bronze to ember as bytes arrive, MB / speed / ETA, pause-resume.
  import { app, progressPct } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { ago, bytes, duration, rate } from "$lib/format";
  import Icon from "./Icon.svelte";

  let { compact = false }: { compact?: boolean } = $props();
  const e = $derived(app.engine);
  const p = $derived(e?.progress ?? null);
  const pct = $derived(progressPct(p));
  const active = $derived(e?.play === "Updating" || e?.play === "Paused" || e?.play === "Checking");
  const steps = ["download", "verify", "apply"] as const;
  const stepIndex = $derived(!p ? -1 : p.phase === "checking" ? -1 : p.phase === "downloading" || p.phase === "repairing" ? 0 : p.phase === "verifying" || p.phase === "staging" ? 1 : 2);
  const title = $derived(
    e?.play === "Paused" ? "Paused" :
    e?.play === "Checking" ? "Checking files" :
    p?.phase === "repairing" ? "Repairing files" :
    p?.phase === "downloading" ? `Downloading ${e?.targetVersion}` :
    p?.phase === "verifying" ? "Verifying downloads" :
    p?.phase === "applying" || p?.phase === "staging" ? "Applying update" :
    p?.phase === "committing" ? "Finishing" : "Ready"
  );
  // bronze → ember as it heats
  const heat = $derived(`hsl(${32 - pct * 0.14} ${70 + pct * 0.25}% ${46 + pct * 0.08}%)`);
</script>

{#if active && p}
  <section class="pc panel" class:compact aria-label="Update progress" aria-live="polite">
    <header>
      <span class="ttl">
        {#if e?.play !== "Paused"}<span class="spin" aria-hidden="true"></span>{/if}
        {title}
      </span>
      <span class="pct num">{pct}%</span>
    </header>
    {#if p.phase !== "checking"}
      <ol class="steps" aria-label="Phases">
        {#each steps as s, i}
          <li class:done={i < stepIndex} class:now={i === stepIndex}><span class="pip"></span>{s}</li>
        {/each}
      </ol>
    {/if}
    <div class="file mono" title={p.current[0]}>{p.current[0] ?? "…"}</div>
    <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={pct} aria-label="Progress">
      <div class="fill" class:paused={e?.play === "Paused"} style:width={`${pct}%`} style:--heat={heat}></div>
    </div>
    <footer>
      {#if p.phase === "checking"}
        <span class="num">{p.filesDone.toLocaleString("en-US")} / {p.filesTotal.toLocaleString("en-US")} files</span>
      {:else}
        <span class="num">{bytes(p.bytesDone).replace(" MB", "")} / {bytes(p.bytesTotal)}</span>
        {#if e?.play === "Updating" && p.rateBps > 0}
          <span class="num">{rate(p.rateBps)}</span>
          <span class="num">{duration(p.etaSec)}</span>
        {:else if e?.play === "Paused"}
          <span>{p.filesDone}/{p.filesTotal} files</span>
        {/if}
      {/if}
      {#if e?.play === "Updating" && (p.phase === "downloading" || p.phase === "repairing")}
        <button class="link" onclick={() => engine.enginePause()} aria-label="Pause download" title="Pause"><Icon name="pause" size={13} /></button>
      {:else if e?.play === "Paused"}
        <button class="link" onclick={() => engine.engineResume()} aria-label="Resume download" title="Resume"><Icon name="play" size={13} />Resume</button>
      {/if}
    </footer>
  </section>
{:else if e?.play === "Ready" || e?.play === "GameRunning" || e?.play === "Launching"}
  <div class="idle">
    <Icon name="shield" size={16} />
    <span>Up to date · verified {ago(e.lastVerifiedAt ?? app.now, app.now)}</span>
  </div>
{:else if e?.play === "UpdateAvailable"}
  <div class="idle warn">
    <Icon name="download" size={16} />
    <span>Release {e.targetVersion} · {e.updateFiles} files · {bytes(e.updateBytes)}</span>
  </div>
{/if}

<style>
  .pc { padding: 10px 12px 9px; border-radius: var(--radius); display: grid; gap: 6px; background: rgba(8, 7, 6, 0.7); }
  header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .ttl { display: flex; align-items: center; gap: 8px; font-size: 0.82rem; font-weight: 650; color: var(--gold-100); }
  .pct { font-family: var(--f-display); font-weight: 800; color: var(--gold-50); font-size: 0.95rem; }
  .spin { width: 12px; height: 12px; border-radius: 50%; border: 2px solid rgba(255, 190, 110, 0.25); border-top-color: var(--ember-300); animation: spin 0.9s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .steps { display: flex; gap: 12px; margin: 0; padding: 0; list-style: none; font-size: 0.66rem; letter-spacing: 0.14em; text-transform: uppercase; color: var(--text-4); font-weight: 700; }
  .steps li { display: flex; align-items: center; gap: 5px; }
  .pip { width: 6px; height: 6px; transform: rotate(45deg); background: var(--text-4); }
  .steps .done { color: var(--text-2); }
  .steps .done .pip { background: var(--gold-400); }
  .steps .now { color: var(--ember-200); }
  .steps .now .pip { background: var(--ember-400); box-shadow: 0 0 8px var(--ember-400); }
  .file { color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 0.72rem; }
  .bar { position: relative; height: 8px; border-radius: 6px; background: linear-gradient(180deg, #060505, #1a1512); box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.8), 0 1px 0 rgba(255, 230, 190, 0.06); overflow: hidden; }
  .fill {
    position: absolute;
    inset: 0 auto 0 0;
    border-radius: inherit;
    background: linear-gradient(90deg, #7a4718, var(--heat) 70%, #ffd89a);
    box-shadow: 0 0 12px var(--heat);
    transition: width 0.25s linear;
  }
  .fill::after {
    content: "";
    position: absolute;
    right: 0;
    top: -3px;
    bottom: -3px;
    width: 14px;
    background: radial-gradient(closest-side, #fff6dc, rgba(255, 170, 80, 0));
    filter: blur(1px);
  }
  .fill.paused { filter: grayscale(0.6) brightness(0.8); }
  .fill.paused::after { display: none; }
  footer { display: flex; align-items: center; gap: 10px; font-size: 0.72rem; color: var(--text-2); white-space: nowrap; }
  footer > span + span::before { content: "·"; margin-right: 10px; color: var(--text-4); }
  .link { margin-left: auto; display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--line); background: rgba(255, 230, 180, 0.04); color: var(--gold-100); font-size: 0.72rem; font-weight: 650; padding: 3px 9px; border-radius: 5px; }
  .link:hover { border-color: var(--gold-300); }
  .idle { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 8px; background: rgba(127, 207, 142, 0.06); border: 1px solid rgba(127, 207, 142, 0.18); color: #bfe8c6; font-size: 0.78rem; }
  .idle.warn { background: rgba(255, 170, 80, 0.07); border-color: rgba(255, 170, 80, 0.25); color: var(--ember-200); }
</style>
