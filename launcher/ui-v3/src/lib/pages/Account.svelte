<script lang="ts">
  import { className, raceName } from "$lib/i18n/engine-text";
  import { t, tk, tn } from "$lib/i18n";
  import Avatar from "$lib/components/Avatar.svelte";
  // Account: characters (search, filters, sort, card/list, services, soft delete/restore),
  // profile & security, saved accounts quick-switch.
  import { crest, crestIcon, specArt, artFallback } from "$lib/art";
  import { app } from "$lib/app.svelte";
  import * as engine from "$lib/engine";
  import type { CharacterFull, CharService, ClassId, CommandError, DeletedCharacter, SavedAccount } from "$lib/engine";
  import { ago, date } from "$lib/format";
  import { onMount } from "svelte";
  import Icon from "$lib/components/Icon.svelte";
  import Popover from "$lib/components/Popover.svelte";
  import Segmented from "$lib/components/Segmented.svelte";

  let tab = $state<"characters" | "security" | "accounts">("characters");
  let chars = $state<CharacterFull[] | null>(null);
  let deleted = $state<DeletedCharacter[]>([]);
  let saved = $state<SavedAccount[]>([]);
  let q = $state("");
  let cls = $state<ClassId | "all">("all");
  let filter = $state<"all" | "online" | "max" | "leveling" | "service" | "guild" | "idle">("all");
  let sort = $state<"level" | "name" | "cls" | "zone" | "oldest">("level");
  let view = $state<"cards" | "list">("cards");
  let confirmDelete = $state<number | null>(null);
  const IDLE = 30 * 86_400_000;

  async function load() {
    [chars, deleted, saved] = await Promise.all([engine.charactersGet(), engine.deletedCharactersGet(), engine.accountsSaved()]);
  }
  onMount(load);

  const shown = $derived(
    (chars ?? [])
      .filter((c) => !q || [c.name, c.race, c.cls, c.zone, c.guild ?? ""].some((v) => v.toLowerCase().includes(q.toLowerCase())))
      .filter((c) => cls === "all" || c.cls === cls)
      .filter((c) =>
        filter === "online" ? c.online : filter === "max" ? c.level === 60 : filter === "leveling" ? c.level < 60 : filter === "service" ? !!c.pendingService : filter === "guild" ? !!c.guild : filter === "idle" ? app.now - c.lastSeen > IDLE : true,
      )
      .sort((a, b) => (sort === "level" ? b.level - a.level : sort === "name" ? a.name.localeCompare(b.name) : sort === "cls" ? a.cls.localeCompare(b.cls) : sort === "zone" ? a.zone.localeCompare(b.zone) : a.lastSeen - b.lastSeen)),
  );
  const svcLabel = $derived<Record<CharService, string>>({ rename: t("acct.svc.rename"), faction: t("acct.svc.faction"), race: t("acct.svc.race"), customize: t("acct.svc.customize") });

  async function service(c: CharacterFull, s: CharService, close: () => void) {
    close();
    try {
      chars = await engine.characterService(c.guid, s);
      app.toast("success", t("acct.svcQueued", { svc: svcLabel[s], name: c.name }));
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }
  async function del(c: CharacterFull) {
    try {
      await engine.characterDelete(c.guid);
      confirmDelete = null;
      await load();
      app.toast("info", t("acct.deletedToast", { name: c.name }));
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }

  async function unstuck(c: CharacterFull, close: () => void) {
    close();
    try {
      const r = await engine.characterUnstuck(c.guid);
      chars = await engine.charactersGet();
      app.toast("success", r.zone ? t("acct.unstuckZone", { name: c.name, zone: r.zone }) : t("acct.unstuck", { name: c.name }));
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }
  async function restore(d: DeletedCharacter) {
    try {
      await engine.characterRestore(d.guid);
      await load();
      app.toast("success", t("acct.restored", { name: d.name }));
    } catch (e) {
      app.toast("warn", (e as CommandError).message);
    }
  }

  // security
  let oldPw = $state("");
  let newPw = $state("");
  let newPw2 = $state("");
  let pwErr = $state("");
  async function changePw(e: SubmitEvent) {
    e.preventDefault();
    pwErr = newPw !== newPw2 ? t("acct.pwMismatch") : "";
    if (pwErr) return;
    try {
      await engine.accountChangePassword(oldPw, newPw);
      app.toast("success", t("acct.pwChanged"));
      oldPw = newPw = newPw2 = "";
    } catch (err) {
      pwErr = (err as CommandError).message;
    }
  }
</script>

<div class="page">
  <header class="page-head">
    <div class="who">
      <span class="avatar xl"><Avatar size={32} /></span>
      <div>
        <div class="eyebrow">{t("acct.eyebrow")}</div>
        <h1 class="h-display">{app.session?.account.name}</h1>
        <p>{chars ? tn("acct.chars", chars.length) : "…"} · {t("acct.signedInOn", { device: app.session?.deviceName || t("acct.thisPc") })} · {t("acct.sessionUntil", { date: app.session?.expiresAt ? date(app.session.expiresAt) : "—" })}</p>
      </div>
    </div>
    <Segmented label={t("acct.section")} value={tab} options={[{ value: "characters", label: t("game.characters") }, { value: "security", label: t("acct.security") }, { value: "accounts", label: t("acct.saved") }]} onchange={(v) => (tab = v)} />
  </header>

  {#if tab === "characters"}
    <div class="toolbar">
      <div class="search-box">
        <Icon name="search" />
        <label class="sr-only" for="cq">{t("armory.search")}</label>
        <input id="cq" class="input" placeholder={t("acct.searchPlaceholder")} bind:value={q} />
      </div>
      <label class="sr-only" for="cls">{t("stats.col.class")}</label>
      <select id="cls" class="input sel" bind:value={cls}>
        <option value="all">{t("acct.allClasses")}</option>
        {#each ["warrior", "paladin", "hunter", "rogue", "priest", "shaman", "mage", "warlock", "druid"] as c}<option value={c}>{className(c)}</option>{/each}
      </select>
      <label class="sr-only" for="sort">{t("browse.sort")}</label>
      <select id="sort" class="input sel" bind:value={sort}>
        <option value="level">{t("acct.sort.level")}</option><option value="name">{t("acct.sort.name")}</option><option value="cls">{t("acct.sort.class")}</option><option value="zone">{t("acct.sort.zone")}</option><option value="oldest">{t("acct.sort.oldest")}</option>
      </select>
      <div class="viewtog" role="group" aria-label={t("acct.view")}>
        <button class="icon-btn" aria-label={t("acct.cardView")} aria-pressed={view === "cards"} onclick={() => (view = "cards")}><Icon name="grid" /></button>
        <button class="icon-btn" aria-label={t("acct.listView")} aria-pressed={view === "list"} onclick={() => (view = "list")}><Icon name="list" /></button>
      </div>
    </div>
    <div class="toolbar" role="group" aria-label={t("acct.statusFilter")}>
      {#each [["all", t("browse.ownAll")], ["online", t("realm.onlineCap")], ["max", t("stats.tile.level", { n: 60 })], ["leveling", t("acct.f.leveling")], ["service", t("acct.f.service")], ["guild", t("acct.f.guild")], ["idle", t("acct.f.idle")]] as const as [v, l]}
        <button class="chip" aria-pressed={filter === v} onclick={() => (filter = v)}>{l}</button>
      {/each}
    </div>

    {#if !chars}
      <div class="cards">{#each Array(6) as _}<div class="skel card-skel"></div>{/each}</div>
    {:else if !shown.length}
      <div class="empty panel"><Icon name="users" size={28} />{t("acct.noMatch")}</div>
    {:else}
      <div class={view === "cards" ? "cards" : "rows"}>
        {#each shown as c (c.guid)}
          <article class="ch panel cls-{c.cls}" class:row={view === "list"}>
            {#if view === "cards"}<div class="banner" aria-hidden="true"><img src={specArt(c.cls)} use:artFallback alt="" loading="lazy" decoding="async" /></div>{/if}
            <div class="crest" aria-hidden="true"><span class="ini cls-{c.cls}"><Avatar cls={c.cls} size={view === "cards" ? 40 : 22} /></span><img src={view === "cards" ? crest(c.cls) : crestIcon(c.cls)} use:artFallback alt="" /></div>
            <div class="ci">
              <h2 class="cn-h">{c.name}{#if c.online}<span class="on"><i class="pres online"></i>{t("realm.onlineCap")}</span>{/if}</h2>
              <div class="cl">{t("armory.level", { n: c.level })} {raceName(c.race)} <span class="cc">{className(c.cls)}</span></div>
              <div class="cz"><Icon name="mountain" size={12} />{c.zone}{#if c.guild}{" · "}&lt;{c.guild}&gt;{/if}</div>
              {#if view === "cards"}<div class="cs dim">{tk(`faction.${c.faction.toLowerCase()}`, c.faction)} · {c.lastSeen ? t("acct.lastSeen", { ago: ago(c.lastSeen, app.now) }) : t("acct.notPlayed")}</div>{/if}
              {#if c.pendingService}<div class="svc"><Icon name="clock" size={12} />{t("acct.svcPending", { svc: svcLabel[c.pendingService] })}</div>{/if}
            </div>
            <div class="ca">
              {#if confirmDelete === c.guid}
                <span class="dim small">{t("acct.confirmDelete", { name: c.name })}</span>
                <button class="btn sm ghost" onclick={() => (confirmDelete = null)}>{t("common.cancel")}</button>
                <button class="btn sm danger" onclick={() => del(c)}>{t("acct.delete")}</button>
              {:else}
                <Popover label={t("acct.servicesFor", { name: c.name })} textTrigger width={220} buttonClass="btn sm">
                  {#snippet trigger()}{t("acct.services")}<Icon name="chevDown" size={13} />{/snippet}
                  {#snippet children(close)}
                    <div class="mi-head">{t("acct.applyTo", { name: c.name })}</div>
                    {#each Object.entries(svcLabel) as [k, l]}
                      <button class="mi" onclick={() => service(c, k as CharService, close)}><span class="grow">{l}</span></button>
                    {/each}
                    <button class="mi" onclick={() => unstuck(c, close)}><span class="grow">{t("acct.unstuckMenu")}</span></button>
                  {/snippet}
                </Popover>
                <button class="icon-btn" aria-label={t("acct.deleteNamed", { name: c.name })} title={t("acct.deleteTip")} onclick={() => (confirmDelete = c.guid)}><Icon name="trash" size={16} /></button>
              {/if}
            </div>
          </article>
        {/each}
      </div>
    {/if}

    {#if deleted.length}
      <section class="panel pad del" aria-labelledby="delh">
        <div class="section-head"><h2 class="h-section" id="delh">{t("acct.deleted")}</h2></div>
        {#each deleted as d (d.guid)}
          <div class="drow cls-{d.cls}">
            <b class="cn">{d.name}</b><span class="dim">{t("armory.level", { n: d.level })} {raceName(d.race)} {className(d.cls)}</span>
            <span class="grow"></span>
            {#if d.purgeAt}<span class="dim small">{tn("acct.purgeIn", Math.ceil((d.purgeAt - app.now) / 86_400_000))}</span>{/if}
            <button class="btn sm" onclick={() => restore(d)}><Icon name="restore" size={14} />{t("settings.restore")}</button>
          </div>
        {/each}
      </section>
    {/if}
  {:else if tab === "security"}
    <div class="two">
      <section class="panel pad">
        <h2 class="h-section">{t("acct.session")}</h2>
        <dl class="kv">
          <div><dt>{t("welcome.account")}</dt><dd>{app.session?.account.name}</dd></div>
          <div><dt>{t("acct.thisDevice")}</dt><dd>{app.session?.deviceName}</dd></div>
          <div><dt>{t("acct.sessionExpires")}</dt><dd>{app.session?.expiresAt ? date(app.session.expiresAt) : "—"}</dd></div>
          <div><dt>{t("acct.feedAccess")}</dt><dd>{app.session?.feedToken.channels.map((c) => (c === "stable" ? "Live" : "PTR")).join(" + ")}</dd></div>
          <div><dt>{t("acct.storedWith")}</dt><dd>{t("acct.dpapi")}</dd></div>
        </dl>
        <button class="btn danger" onclick={async () => { await engine.authLogout(); app.session = null; }}><Icon name="logout" size={15} />{t("acct.signOutPc")}</button>
      </section>
      <section class="panel pad">
        <h2 class="h-section">{t("acct.changePw")}</h2>
        <form class="pw" onsubmit={changePw}>
          <div class="field"><label for="op">{t("acct.currentPw")}</label><input id="op" class="input" type="password" autocomplete="current-password" bind:value={oldPw} /></div>
          <div class="field"><label for="np">{t("acct.newPw")}</label><input id="np" class="input" type="password" autocomplete="new-password" bind:value={newPw} aria-invalid={!!pwErr} aria-describedby="nph" /><span class="hint" id="nph">{t("acct.newPwHint")}</span></div>
          <div class="field"><label for="np2">{t("acct.repeatPw")}</label><input id="np2" class="input" type="password" autocomplete="new-password" bind:value={newPw2} aria-invalid={!!pwErr} /></div>
          {#if pwErr}<p class="error-text" role="alert">{pwErr}</p>{/if}
          <button class="btn gold">{t("acct.changePw")}</button>
        </form>
      </section>
    </div>
  {:else}
    <section class="panel pad">
      <h2 class="h-section">{t("acct.saved")}</h2>
      <p class="dim small">{t("acct.savedHint")}</p>
      <div class="accts">
        {#each saved as a}
          <div class="acct-row">
            <span class="avatar"><Avatar size={18} /></span>
            <span class="at"><b>{a.name}</b><span class="dim">{t("welcome.lastUsed", { ago: ago(a.lastUsed, app.now) })}</span></span>
            {#if a.name === app.session?.account.name}<span class="cur">{t("acct.active")}</span>{:else}
              <button class="btn sm" onclick={async () => { app.session = await engine.accountSwitch(a.name); app.toast("success", t("acct.switched", { name: a.name })); }}><Icon name="swap" size={14} />{t("acct.switch")}</button>
            {/if}
            <button class="icon-btn" aria-label={t("acct.forget", { name: a.name })} onclick={async () => (saved = await engine.accountForget(a.name))}><Icon name="trash" size={15} /></button>
          </div>
        {/each}
      </div>
      <button class="btn" onclick={() => (app.session = null)}><Icon name="plus" size={15} />{t("acct.add")}</button>
    </section>
  {/if}
</div>

<style>
  .who { display: flex; align-items: center; gap: 16px; }
  .avatar.xl { width: 64px; height: 64px; font-size: 1.6rem; background: var(--avatar-me); }
  .sel { width: auto; min-width: 150px; }
  .viewtog { display: flex; gap: 2px; padding: 2px; border-radius: var(--r-xs); background: var(--surface); }
  .viewtog .icon-btn { width: 30px; height: 30px; }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(264px, 1fr)); gap: 12px; }
  .rows { display: grid; gap: 4px; }
  .card-skel { height: 230px; }
  .ch { display: grid; grid-template-columns: auto 1fr; gap: 6px 14px; padding: 0 16px 14px; overflow: hidden; transition: background var(--t-fast); }
  .ch:hover { background: var(--surface-2); }
  /* cards: the action row sits at the bottom of every card, so the rows line up across a row of cards */
  .ch:not(.row) { grid-template-rows: auto 1fr auto; }
  .ch:not(.row) .ca { align-self: end; }
  .banner { grid-column: 1 / -1; position: relative; height: 96px; margin: 0 -16px; background: var(--bg-raised); overflow: hidden; }
  .banner img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 22%; }
  .banner::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, transparent 35%, var(--surface) 100%), linear-gradient(90deg, color-mix(in srgb, var(--cls) 14%, transparent), transparent 60%); transition: opacity var(--t-fast); }
  .ch:hover .banner::after { background: linear-gradient(180deg, transparent 35%, var(--surface-2) 100%); }
  .banner::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 2px; background: var(--cls); z-index: 1; }
  .crest { position: relative; display: grid; place-items: center; width: 52px; height: 60px; margin-top: -34px; color: var(--cls); font-family: var(--f-head); font-weight: 700; font-size: 1.15rem; }
  .crest img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.6)); }
  .crest:has(img:not([data-missing])) .ini { visibility: hidden; }
  .ci { padding-top: 2px; }
  .ch.row { grid-template-columns: auto 1fr auto; align-items: center; box-shadow: inset 3px 0 0 var(--cls); padding: 8px 12px; }
  .ch.row .crest { width: 32px; height: 32px; margin: 0; border-radius: var(--r-xs); overflow: hidden; background: var(--avatar-bg); font-size: 0.9rem; }
  .ch.row .crest img { filter: none; }
  .ci { min-width: 0; display: grid; gap: 3px; }
  .cn-h { margin: 0; display: flex; align-items: center; gap: 10px; font-size: 1.1rem; font-weight: 700; color: var(--cls); }
  .on { display: inline-flex; align-items: center; gap: 5px; font-family: var(--f-ui); font-size: 0.78rem; font-weight: 600; color: var(--ok); }
  .cl { font-size: 0.92rem; color: var(--text); }
  .cc { color: var(--cls); font-weight: 600; }
  .cz, .svc { display: flex; align-items: center; gap: 5px; font-size: 0.84rem; color: var(--text-2); }
  .svc { color: var(--warn); }
  .cs { font-size: 0.8rem; }
  .ca { grid-column: 1 / -1; display: flex; align-items: center; justify-content: flex-end; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
  .row .ca { grid-column: auto; margin: 0; }
  .ca :global(.btn.sm) { gap: 5px; }
  .small { font-size: 0.82rem; }
  .del { display: grid; gap: 6px; }
  .drow { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: var(--r-xs); background: var(--bg-raised); font-size: 0.9rem; }
  .drow .cn { color: var(--cls); }
  .grow { flex: 1; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }
  .kv { display: grid; gap: 10px; margin: 14px 0 16px; }
  .kv div { display: flex; justify-content: space-between; gap: 10px; border-bottom: 1px solid var(--line); padding-bottom: 8px; font-size: 0.92rem; }
  .kv dt { color: var(--text-3); }
  .kv dd { margin: 0; color: var(--text); font-weight: 600; }
  .pw { display: grid; gap: 12px; margin-top: 12px; }
  .accts { display: grid; gap: 4px; margin: 12px 0 14px; }
  .acct-row { display: flex; align-items: center; gap: 12px; padding: 8px 10px; border-radius: var(--r-xs); background: var(--bg-raised); }
  .at { flex: 1; display: grid; font-size: 0.82rem; }
  .at b { font-size: 0.98rem; color: var(--link); font-weight: 500; }
  .cur { font-size: 0.76rem; font-weight: 700; text-transform: uppercase; color: var(--ok); }
  @container page (max-width: 820px) { .two { grid-template-columns: 1fr; } }
</style>
