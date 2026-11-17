<script lang="ts">
  import { t, tn, dt } from "$lib/i18n";
  // Pre-download of the channel's next patch (LAUNCHER.md §3.13), under the Play button on the game page:
  // "Pre-download 1.3.0 available — 512 MB" with a button → progress with pause / resume → "Ready — goes live
  // <local date and time>" with a countdown. The patch is never installed before its go-live; at go-live the
  // launcher installs it from the downloaded files (the Play button shows that as a normal update).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import { bytes, clock, duration, rate } from "$lib/format";
  import Icon from "./Icon.svelte";

  const pd = $derived(app.engine?.predownload ?? null);
  const pct = $derived(pd ? engine.predownloadPct(pd) : 0);
  const when = $derived(pd ? dt(pd.goLiveAt, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
  const left = $derived(pd ? engine.goLiveCountdown(pd.goLiveAt, app.now) : null);
  const busy = $derived(app.engine?.play === "Updating" || app.engine?.play === "Launching");

  // once: "pre-downloaded" toast when a download in this session completes
  let prev: string | null = null;
  $effect(() => {
    const ph = pd?.phase ?? null;
    if (prev === "downloading" && ph === "ready" && pd) app.toast("success", t("predl.doneToast", { v: pd.version }));
    prev = ph;
  });

  // go-live reached while the launcher is open: re-check, so the update (from the downloaded files) shows at once
  let liveChecked = false;
  $effect(() => {
    if (pd?.phase === "ready" && left?.done && !liveChecked) {
      liveChecked = true;
      void engine.engineCheck().catch(() => {});
    }
  });

  async function start() {
    await app.attempt(() => engine.predownloadStart());
  }
  async function pause() {
    await app.attempt(() => engine.predownloadPause());
  }
</script>

{#if pd}
  <section class="predl {pd.phase}" aria-label={t("predl.title")} aria-live="polite" data-testid="predownload">
    {#if pd.phase === "ready"}
      <div class="head">
        <span class="ic ok" aria-hidden="true"><Icon name="checkCircle" size={18} /></span>
        <div class="txt">
          <b>{left?.done ? t("predl.liveNow", { v: pd.version }) : t("predl.ready", { when })}</b>
          <span class="sub num">{t("predl.readySub", { v: pd.version, size: bytes(pd.bytesTotal) })}</span>
        </div>
      </div>
      {#if left && !left.done}
        <div class="count" role="timer" aria-label={`${t("predl.goesLiveIn")} ${left.days ? tn("predl.days", left.days) + " " : ""}${clock(left.hours * 3600 + left.minutes * 60 + left.seconds)}`}>
          <span class="cl">{t("predl.goesLiveIn")}</span>
          <span class="cv num">{#if left.days}{tn("predl.days", left.days)}{" "}{/if}{clock(left.hours * 3600 + left.minutes * 60 + left.seconds)}</span>
        </div>
      {/if}
    {:else}
      <div class="head">
        <span class="ic" aria-hidden="true"><Icon name={pd.phase === "error" ? "alert" : "download"} size={18} /></span>
        <div class="txt">
          <b>
            {#if pd.phase === "downloading"}{t("predl.downloading", { v: pd.version })}
            {:else if pd.phase === "paused"}{t("predl.paused")}
            {:else if pd.phase === "error"}{t("predl.failed")}
            {:else}{t("predl.available", { v: pd.version })}{/if}
          </b>
          <span class="sub num">
            {#if pd.phase === "available"}{t("predl.availableSub", { size: bytes(pd.bytesTotal), when })}
            {:else if pd.phase === "error"}{pd.message ?? ""}
            {:else if pd.phase === "paused" && pd.reason === "update"}{t("predl.pausedForUpdate")}
            {:else}{bytes(pd.bytesDone)} / {bytes(pd.bytesTotal)}{#if pd.phase === "downloading" && pd.rateBps > 0}{" · "}{rate(pd.rateBps)} · {t("play.left", { t: duration(pd.etaSec) })}{/if}{/if}
          </span>
        </div>
        {#if pd.phase === "downloading"}
          <button class="btn sm grey act" aria-label={t("predl.pauseAria")} onclick={pause}><Icon name="pause" size={14} />{t("play.pause")}</button>
        {:else if pd.phase === "paused" || pd.phase === "error"}
          <button class="btn sm primary act" aria-label={t("predl.resumeAria")} disabled={busy} onclick={start}><Icon name={pd.phase === "error" ? "refresh" : "play"} size={14} />{pd.phase === "error" ? t("common.retry") : t("play.resume")}</button>
        {/if}
      </div>
      {#if pd.phase === "downloading" || pd.phase === "paused"}
        <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={pct} aria-label={t("predl.progress")}>
          <span class="fill" class:paused={pd.phase === "paused"} style:width={`${pct}%`}></span>
        </div>
      {:else if pd.phase === "available"}
        <p class="hint">{t("predl.hint")}</p>
        <button class="btn primary go" aria-label={t("predl.startAria", { v: pd.version, size: bytes(pd.bytesTotal) })} disabled={busy} onclick={start}><Icon name="download" size={16} />{t("predl.start")}</button>
      {/if}
    {/if}
  </section>
{/if}

<style>
  .predl { display: grid; gap: 8px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, 0.2); border-radius: var(--r-s); background: color-mix(in srgb, var(--scrim) 78%, transparent); backdrop-filter: blur(6px); }
  .predl.ready { border-color: color-mix(in srgb, var(--ok) 55%, transparent); }
  .predl.error { border-color: var(--err-line); }
  .head { display: flex; align-items: flex-start; gap: 10px; min-width: 0; }
  .ic { flex: none; display: grid; place-items: center; width: 22px; height: 22px; margin-top: 1px; color: var(--link); }
  .ic.ok { color: var(--ok); }
  .error .ic { color: var(--err-text); }
  .txt { display: grid; gap: 2px; flex: 1; min-width: 0; }
  .txt b { font-size: 0.92rem; font-weight: 700; line-height: 1.25; color: var(--text); }
  .sub { font-size: 0.82rem; color: var(--text-2); overflow-wrap: anywhere; }
  .error .sub { color: var(--err-text); }
  .act { flex: none; gap: 5px; }
  .hint { margin: 0; font-size: 0.8rem; line-height: 1.35; color: var(--text-3); }
  .go { width: 100%; --h: 34px; gap: 8px; }
  .bar { height: 4px; border-radius: 2px; background: rgba(255, 255, 255, 0.12); overflow: hidden; }
  .fill { display: block; height: 100%; background: var(--accent); transition: width 0.25s linear; }
  .fill.paused { background: var(--text-3); }
  .count { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding-top: 6px; border-top: 1px solid rgba(255, 255, 255, 0.12); }
  .cl { font-size: 0.8rem; color: var(--text-2); }
  .cv { font-family: var(--f-head); font-weight: 700; font-size: 1.05rem; color: var(--text); }
</style>
