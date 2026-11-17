<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { num, t, tn } from "$lib/i18n";
  // Tools & Diagnostics (§2.9, §2.12 + support QoL): health checks, verify/repair, folders, cache,
  // diagnostics export with preview, copy summary, error codes with plain-language fixes, log tail.
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { Diagnostics, ErrorCodeHelp, FolderKind, VerifyReport } from "$lib/engine";
  import { bytes } from "$lib/format";
  import { onMount } from "svelte";
  import Icon, { type IconName } from "$lib/components/Icon.svelte";

  let diag = $state<Diagnostics | null>(null);
  let codes = $state<ErrorCodeHelp[]>([]);
  let report = $state<VerifyReport | null>(null);
  let verifying = $state(false);
  let exporting = $state(false);
  let showExport = $state(false);
  let codeQ = $state("");
  async function load() {
    diag = null;
    [diag, codes] = await Promise.all([engine.diagnosticsGet(), engine.errorCodesGet()]);
  }
  onMount(load);
  const folders = $derived<{ k: FolderKind; l: string; i: IconName }[]>([
    { k: "game", l: t("wz.gameFolder"), i: "folder" },
    { k: "addons", l: "AddOns", i: "puzzle" },
    { k: "config", l: t("diag.wtf"), i: "gear" },
    { k: "logs", l: t("diag.logs"), i: "scroll" },
    { k: "screenshots", l: t("page.screenshots"), i: "image" },
  ]);
  const helped = $derived(codes.map((c) => ({ code: c.code, ...et.errHelp(c) })));
  const shownCodes = $derived(helped.filter((c) => !codeQ || (c.code + c.title + c.fix).toLowerCase().includes(codeQ.toLowerCase())));
  async function copy(text: string, what: string) {
    try {
      await navigator.clipboard.writeText(text);
      app.toast("success", t("diag.copied", { what }));
    } catch {
      app.toast("warn", t("dlg.noClipboard"));
    }
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.diagnostics")}</h1>
      <p>{t("diag.intro")}</p>
    </div>
    <div class="toolbar">
      <button class="btn" onclick={load}><Icon name="refresh" size={15} />{t("diag.rerun")}</button>
      <button class="btn" onclick={() => app.go("bugs")}><Icon name="bug" size={15} />{t("page.bugs")}</button>
      <button class="btn" onclick={async () => copy(await engine.diagnosticsSummary(), t("diag.summary"))}><Icon name="copy" size={15} />{t("diag.copySummary")}</button>
      <button class="btn gold" onclick={() => (showExport = !showExport)} aria-expanded={showExport}><Icon name="download" size={15} />{t("dlg.exportDiag")}</button>
    </div>
  </header>

  {#if showExport && diag}
    <section class="panel pad export" aria-label={t("diag.exportPreview")}>
      <h2 class="h-section">{t("diag.zipContains")}</h2>
      <ul class="files">{#each diag.exportContents as f}<li class="mono"><Icon name="check" size={13} />{f}</li>{/each}</ul>
      <p class="dim small">{t("diag.redacted")}</p>
      <button class="btn gold" disabled={exporting} onclick={async () => { exporting = true; const p = await app.attempt(() => engine.diagnosticsExport()); exporting = false; showExport = false; if (p) app.toast("success", t("common.savedTo", { path: p })); }}>{exporting ? t("diag.packing") : t("diag.saveZip")}</button>
    </section>
  {/if}

  <div class="cols">
    <section class="panel pad" aria-labelledby="hc">
      <div class="section-head"><h2 class="h-section" id="hc">{t("diag.health")}</h2></div>
      <ul class="checks">
        {#if !diag}
          {#each Array(8) as _}<li class="skel h22"></li>{/each}
        {:else}
          {#each diag.checks as c}
            <li class={c.status}>
              <span class="st"><Icon name={c.status === "ok" ? "check" : c.status === "warn" ? "alert" : "xCircle"} size={14} stroke={2.4} /></span>
              <span class="cl">{c.label}</span>
              <span class="cd">{c.detail}</span>
            </li>
          {/each}
        {/if}
      </ul>
    </section>

    <section class="panel pad" aria-labelledby="sys">
      <div class="section-head"><h2 class="h-section" id="sys">{t("diag.thisPc")}</h2></div>
      <dl class="sys">
        {#if diag}
          {#each diag.system as s}<div><dt>{s.label}</dt><dd>{s.value}</dd></div>{/each}
        {:else}
          {#each Array(6) as _}<div class="skel h22"></div>{/each}
        {/if}
      </dl>
    </section>
  </div>

  <div class="cols">
    <section class="panel pad" aria-labelledby="fl">
      <div class="section-head"><h2 class="h-section" id="fl">{t("diag.gameFiles")}</h2></div>
      <div class="acts">
        <button class="btn" disabled={verifying} onclick={async () => { verifying = true; report = (await app.attempt(() => engine.engineVerify())) ?? report; verifying = false; }}><Icon name="check" size={15} />{verifying ? t("play.verifying") : t("diag.verify")}</button>
        <button class="btn" onclick={() => (app.dialog = { kind: "repair" })}><Icon name="wrench" size={15} />{t("play.repairMenu")}</button>
        <button class="btn" onclick={async () => { const r = await app.attempt(() => engine.clearWdbCache()); if (r) app.toast("success", t("play.wdbCleared", { size: bytes(r.freedBytes) })); }}><Icon name="trash" size={15} />{t("play.clearWdb")}</button>
      </div>
      {#if report}
        <div class="report">
          <div><span class="big num ok">{num(report.ok)}</span>OK</div>
          <div><span class="big num warn">{report.modified.length}</span>{t("diag.modified")}</div>
          <div><span class="big num err">{report.missing.length}</span>{t("diag.missing")}</div>
          <div><span class="big num">{report.toggles.length}</span>{t("diag.toggles")}</div>
        </div>
        <ul class="rlist mono">
          {#each report.modified as f}<li class="warn">{t("diag.modified")} · {f}</li>{/each}
          {#each report.missing as f}<li class="err">{t("diag.missing")} · {f}</li>{/each}
          {#each report.toggles as f}<li>{t("diag.kept")} · {f}</li>{/each}
          {#each report.foreignMpqs as f}<li class={f.overridesDbc ? "err" : "warn"}>{t("diag.foreign")} · {f.path}{f.overridesDbc ? ` · ${t("diag.overridesDbc")}` : ""}</li>{/each}
        </ul>
      {/if}
      {#if app.clientArt}
        {@const a = app.clientArt}
        <p class="dim art-line" role="status">
          <Icon name="image" size={14} />{t("diag.art")}
          {a.running ? t("diag.artExtracting", { done: a.done, total: a.total }) : a.ready ? tn("diag.artImages", a.files) : a.error ? t("diag.artError", { error: a.error }) : t("diag.artNone")}
          <button class="btn sm ghost" disabled={a.running || !a.source} onclick={async () => { try { app.clientArt = await engine.clientArtExtract(); } catch (err) { app.toast("warn", (err as { message: string }).message); } }}>{a.ready ? t("diag.reExtract") : t("diag.extract")}</button>
        </p>
      {/if}
      <div class="fold">
        {#each folders as f}<button class="btn sm ghost" onclick={() => void app.attempt(() => engine.openFolder(f.k))}><Icon name={f.i} size={14} />{f.l}</button>{/each}
      </div>
    </section>

    <section class="panel pad" aria-labelledby="ec">
      <div class="section-head"><h2 class="h-section" id="ec">{t("diag.codes")}</h2></div>
      <div class="search-box sm">
        <Icon name="search" size={16} />
        <label class="sr-only" for="ecq">{t("diag.searchCodes")}</label>
        <input id="ecq" class="input" placeholder={t("diag.codesPlaceholder")} bind:value={codeQ} />
      </div>
      <ul class="codes">
        {#each shownCodes as c}
          <li>
            <div class="ch"><span class="code mono">{c.code}</span><b>{c.title}</b><button class="icon-btn" aria-label={t("diag.copyCode", { code: c.code })} onclick={() => copy(`${c.code} — ${c.title}: ${c.fix}`, c.code)}><Icon name="copy" size={14} /></button></div>
            <p>{c.fix}</p>
          </li>
        {/each}
      </ul>
    </section>
  </div>

  <section class="panel pad" aria-labelledby="lt">
    <div class="section-head"><h2 class="h-section" id="lt">{t("diag.recentLog")}</h2><button class="btn sm ghost" onclick={() => engine.openFolder("logs")}><Icon name="folder" size={14} />{t("dlg.openLogs")}</button></div>
    <pre class="log mono">{#if diag}{#each diag.logTail as l}<span class="ts">{l.ts}</span> <span class="lv {l.level}">{l.level.padEnd(5)}</span> <span class="tg">{l.target}</span> {l.msg}
{/each}{/if}</pre>
  </section>
</div>

<style>
  .small { font-size: 0.84rem; }
  .export { display: grid; gap: 10px; justify-items: start; }
  .files { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 4px 20px; font-size: 0.86rem; color: var(--text-2); }
  .files li { display: flex; align-items: center; gap: 6px; }
  .files :global(svg) { color: var(--ok); }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }
  .checks { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
  .checks .skel { margin: 6px 0; }
  .checks li { display: grid; grid-template-columns: 22px 1fr; gap: 0 10px; padding: 7px 4px; border-bottom: 1px solid var(--line); }
  .st { grid-row: span 2; display: grid; place-items: center; width: 20px; height: 20px; border-radius: 50%; margin-top: 1px; background: color-mix(in srgb, var(--ok) 14%, transparent); color: var(--ok); }
  .warn .st { background: color-mix(in srgb, var(--warn) 14%, transparent); color: var(--warn); }
  .fail .st { background: color-mix(in srgb, var(--err) 14%, transparent); color: var(--err); }
  .cl { font-size: 0.94rem; font-weight: 600; color: var(--text); }
  .cd { font-size: 0.82rem; color: var(--text-3); }
  .sys { margin: 0; display: grid; gap: 0; }
  .sys div { display: grid; grid-template-columns: 110px 1fr; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--line); font-size: 0.9rem; }
  .sys .skel { margin: 6px 0; }
  .sys dt { color: var(--text-3); }
  .sys dd { margin: 0; color: var(--text); }
  .acts, .fold { display: flex; gap: 8px; flex-wrap: wrap; }
  .fold { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line); }
  .art-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 12px 0 0; font-size: 0.86rem; }
  .report { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 14px; }
  .report div { display: grid; padding: 10px; border-radius: var(--r-s); background: var(--bg-raised); font-size: 0.8rem; color: var(--text-3); }
  .big { font-family: var(--f-head); font-size: 1.3rem; font-weight: 700; color: var(--text); }
  .big.ok { color: var(--ok); } .big.warn { color: var(--warn); } .big.err { color: var(--err); }
  .rlist { list-style: none; margin: 10px 0 0; padding: 0; display: grid; gap: 3px; font-size: 0.84rem; color: var(--text-2); }
  .rlist .warn { color: var(--warn); } .rlist .err { color: var(--err-text); }
  .search-box.sm .input { height: 36px; }
  .search-box.sm > :global(svg) { top: 10px; }
  .codes { list-style: none; margin: 10px 0 0; padding: 0; display: grid; gap: 6px; max-height: 340px; overflow-y: auto; }
  .codes li { padding: 10px 12px; border-radius: var(--r-xs); background: var(--bg-raised); }
  .ch { display: flex; align-items: center; gap: 10px; }
  .ch b { flex: 1; font-size: 0.94rem; color: var(--text); }
  .ch .icon-btn { width: 28px; height: 28px; }
  .code { font-size: 0.78rem; color: var(--text); padding: 1px 6px; border-radius: var(--r-xs); background: var(--control); }
  .codes p { margin: 4px 0 0; font-size: 0.88rem; color: var(--text-2); }
  .log { margin: 0; padding: 12px 14px; border-radius: var(--r-xs); background: var(--ink-0); font-size: 0.8rem; line-height: 1.7; color: var(--text-2); overflow-x: auto; white-space: pre; user-select: text; }
  .ts { color: var(--text-4); }
  .tg { color: var(--link); }
  .lv.INFO { color: var(--ok); } .lv.WARN { color: var(--warn); } .lv.ERROR { color: var(--err); } .lv.DEBUG { color: var(--text-3); }
  @container page (max-width: 820px) { .cols { grid-template-columns: 1fr; } .files { grid-template-columns: 1fr; } }
</style>
