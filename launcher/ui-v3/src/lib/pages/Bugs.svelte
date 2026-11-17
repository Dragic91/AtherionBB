<script lang="ts">
  import * as et from "$lib/i18n/engine-text";
  import { t } from "$lib/i18n";
  // Report a bug: category, title, description, optional character + zone, optional diagnostics summary (the same
  // redacted 10 lines as "Copy summary"; never logs or files), sent to bb-api POST /v1/bugs. "My reports" lists the
  // account's reports with their status (GET /v1/bugs/mine).
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { BugCategory, BugField, BugReport, CharacterFull, CommandError } from "$lib/engine";
  import { ago } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";
  import Switch from "$lib/components/Switch.svelte";

  const signedIn = $derived(!!app.session && !app.session.local);
  let chars = $state<CharacterFull[]>([]);
  let reports = $state<BugReport[] | null>(null);
  let loadError = $state("");
  let category = $state<BugCategory | "">("");
  let title = $state("");
  let body = $state("");
  let guid = $state("");
  let zone = $state("");
  let attach = $state(true);
  let summary = $state<string | null>(null);
  let showSummary = $state(false);
  let errors = $state<Partial<Record<BugField, string>>>({});
  let sending = $state(false);
  let sentId = $state<number | null>(null);

  async function loadMine() {
    loadError = "";
    try {
      reports = await engine.bugReportsMine();
    } catch (e) {
      reports = [];
      loadError = (e as CommandError).message;
    }
  }
  onMount(() => {
    if (!signedIn) return;
    void engine.charactersGet().then((c) => (chars = c));
    void loadMine();
  });

  async function preview() {
    showSummary = !showSummary;
    if (showSummary && summary === null) summary = await engine.diagnosticsSummary().catch(() => "");
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    sentId = null;
    const form = { category, title, body, characterGuid: guid ? Number(guid) : null, zone, clientVersion: app.engine?.installedVersion ?? null };
    errors = et.bugFormErrors(form);
    if (Object.keys(errors).length) {
      document.getElementById(`bug-${Object.keys(errors)[0]}`)?.focus();
      return;
    }
    sending = true;
    try {
      const r = await engine.bugReportSubmit(form, attach);
      sentId = r.id;
      category = "";
      title = "";
      body = "";
      guid = "";
      zone = "";
      app.toast("success", t("bugs.sentToast", { id: r.id }));
      await loadMine();
    } catch (err) {
      const ce = err as CommandError;
      if (ce.code === "invalid_input" && ce.details && ["category", "title", "body", "zone"].includes(ce.details)) errors = { [ce.details]: ce.message };
      else app.toast("warn", ce.message);
    } finally {
      sending = false;
    }
  }
  const statusClass: Record<BugReport["status"], string> = { open: "st-open", confirmed: "st-confirmed", fixed: "st-fixed", wontfix: "st-wontfix" };
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">Atherion</div>
      <h1 class="h-display">{t("page.bugs")}</h1>
      <p>{t("bugs.intro")}</p>
    </div>
    <div class="toolbar">
      <button class="btn" onclick={() => app.go("diagnostics")}><Icon name="wrench" size={15} />{t("menu.tools")}</button>
    </div>
  </header>

  {#if !signedIn}
    <section class="panel pad"><p class="dim">{t("bugs.signIn")}</p></section>
  {:else}
    <div class="cols">
      <section class="panel pad" aria-labelledby="bug-new">
        <div class="section-head"><h2 class="h-section" id="bug-new">{t("bugs.new")}</h2></div>
        <form class="form" onsubmit={submit} novalidate data-testid="bug-form">
          <div class="row2">
            <div class="field">
              <label for="bug-category">{t("shop.category")}</label>
              <select id="bug-category" class="input" bind:value={category} aria-invalid={errors.category ? "true" : undefined} aria-describedby={errors.category ? "bug-category-err" : undefined}>
                <option value="" disabled>{t("bugs.chooseCat")}</option>
                {#each engine.BUG_CATEGORIES as c}<option value={c}>{et.bugCategory(c)}</option>{/each}
              </select>
              {#if errors.category}<span class="error-text" id="bug-category-err">{errors.category}</span>{/if}
            </div>
            <div class="field">
              <label for="bug-char">{t("stats.col.character")} <span class="opt">{t("common.optional")}</span></label>
              <select id="bug-char" class="input" bind:value={guid}>
                <option value="">{t("bugs.noChar")}</option>
                {#each chars as c (c.guid)}<option value={String(c.guid)}>{c.name} · {t("armory.level", { n: c.level })} · {c.zone}</option>{/each}
              </select>
            </div>
          </div>
          <div class="field">
            <label for="bug-title">{t("addons.title")}</label>
            <input id="bug-title" class="input" bind:value={title} maxlength={engine.BUG_TITLE.max} placeholder={t("bugs.titlePlaceholder")} autocomplete="off" aria-invalid={errors.title ? "true" : undefined} aria-describedby={errors.title ? "bug-title-err" : undefined} />
            {#if errors.title}<span class="error-text" id="bug-title-err">{errors.title}</span>{/if}
          </div>
          <div class="field">
            <label for="bug-body">{t("bugs.what")}</label>
            <textarea id="bug-body" class="input area" bind:value={body} maxlength={engine.BUG_BODY.max} rows="8" placeholder={t("bugs.bodyPlaceholder")} aria-invalid={errors.body ? "true" : undefined} aria-describedby={`bug-body-hint${errors.body ? " bug-body-err" : ""}`}></textarea>
            <span class="hint" id="bug-body-hint">{t("bugs.bodyHint")} {[...body].length}/{engine.BUG_BODY.max}</span>
            {#if errors.body}<span class="error-text" id="bug-body-err">{errors.body}</span>{/if}
          </div>
          <div class="field">
            <label for="bug-zone">{t("db.type.zone")} <span class="opt">{t("common.optional")}</span></label>
            <input id="bug-zone" class="input" bind:value={zone} maxlength={64} placeholder={t("bugs.zonePlaceholder")} autocomplete="off" aria-invalid={errors.zone ? "true" : undefined} />
            {#if errors.zone}<span class="error-text">{errors.zone}</span>{/if}
          </div>
          <div class="attach">
            <Switch bind:checked={attach} label={t("bugs.attach")} hint={t("bugs.attachHint")} />
            <button type="button" class="btn sm ghost" onclick={preview} aria-expanded={showSummary}><Icon name="eye" size={14} />{showSummary ? t("bugs.hideSent") : t("bugs.showSent")}</button>
          </div>
          {#if showSummary}<pre class="sum mono" aria-label={t("bugs.summaryAria")}>{summary ?? "…"}</pre>{/if}
          <div class="send">
            <button class="btn gold" type="submit" disabled={sending}><Icon name="send" size={15} />{sending ? t("bugs.sending") : t("bugs.send")}</button>
            {#if sentId}<span class="ok-text" role="status"><Icon name="check" size={14} />{t("bugs.sent", { id: sentId })}</span>{/if}
          </div>
        </form>
      </section>

      <section class="panel pad" aria-labelledby="bug-mine">
        <div class="section-head"><h2 class="h-section" id="bug-mine">{t("bugs.mine")}</h2><button class="btn sm ghost" onclick={loadMine}><Icon name="refresh" size={14} />{t("bugs.refresh")}</button></div>
        {#if reports === null}
          {#each Array(3) as _}<div class="skel h48"></div>{/each}
        {:else if loadError}
          <p class="error-text">{loadError}</p>
        {:else if !reports.length}
          <p class="dim">{t("bugs.none")}</p>
        {:else}
          <ul class="mine" data-testid="bug-mine">
            {#each reports as r (r.id)}
              <li>
                <div class="mh">
                  <span class="num rid">#{r.id}</span>
                  <b class="grow">{r.title}</b>
                  <span class="st {statusClass[r.status]}">{et.bugStatus(r.status)}</span>
                </div>
                <div class="meta">{et.bugCategory(r.category)}{r.character ? ` · ${r.character}` : ""}{r.zone ? ` · ${r.zone}` : ""} · {ago(Date.parse(r.createdAt))}{r.source === "web" ? ` · ${t("bugs.fromWeb")}` : ""}{r.diagnosticsAttached ? ` · ${t("bugs.diagAttached")}` : ""}</div>
                {#if r.staffNote}<p class="note"><Icon name="chat" size={13} />{r.staffNote}</p>{/if}
              </li>
            {/each}
          </ul>
        {/if}
      </section>
    </div>
  {/if}
</div>

<style>
  .cols { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 14px; align-items: start; }
  .form { display: grid; gap: 14px; }
  .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .opt { font-weight: 400; color: var(--text-3); }
  .area { height: auto; min-height: 160px; padding: 10px 12px; resize: vertical; line-height: 1.5; }
  .attach { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .sum { margin: 0; padding: 10px 12px; border-radius: var(--r-xs); background: var(--ink-0); font-size: 0.8rem; line-height: 1.6; color: var(--text-2); white-space: pre-wrap; user-select: text; }
  .send { display: flex; align-items: center; gap: 12px; }
  .ok-text { display: inline-flex; align-items: center; gap: 6px; font-size: 0.86rem; color: var(--ok); }
  .h48 { height: 48px; margin-bottom: 8px; }
  .mine { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
  .mine li { padding: 10px 12px; border-radius: var(--r-xs); background: var(--bg-raised); }
  .mh { display: flex; align-items: center; gap: 10px; }
  .mh b { font-size: 0.94rem; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .grow { flex: 1; min-width: 0; }
  .rid { font-size: 0.78rem; color: var(--text-3); }
  .st { flex: none; padding: 1px 8px; border-radius: var(--r-xs); font-size: 0.74rem; font-weight: 700; border: 1px solid currentColor; }
  .st-open { color: var(--link); }
  .st-confirmed { color: var(--warn); }
  .st-fixed { color: var(--ok); }
  .st-wontfix { color: var(--text-3); }
  .meta { margin-top: 3px; font-size: 0.8rem; color: var(--text-3); }
  .note { display: flex; gap: 6px; align-items: flex-start; margin: 6px 0 0; font-size: 0.86rem; color: var(--text-2); }
  .note :global(svg) { flex: none; margin-top: 3px; color: var(--text-3); }
  @container page (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
  @container page (max-width: 560px) { .row2 { grid-template-columns: 1fr; } }
</style>
